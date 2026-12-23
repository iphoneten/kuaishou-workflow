"""Sentence narration adapters. Never replace failed audio with another voice."""
import importlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np


def read_pcm(path):
    """Read sentence samples and measured seconds from the actual WAV."""
    with wave.open(str(path)) as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 24000):
            raise ValueError("配音必须是24000Hz单声道16bit PCM WAV：" + str(path))
        frames = wav.getnframes()
        sample_rate = wav.getframerate()
        data = wav.readframes(frames)
        if len(data) != frames * 2:
            raise ValueError("配音 WAV 数据被截断或不完整：" + str(path))
        samples = np.frombuffer(data, dtype="<i2").copy()
    if not samples.size or not np.isfinite(samples).all() or not np.any(samples):
        raise ValueError("配音信号必须有限且非零，不能为空或静音：" + str(path))
    return samples, frames / sample_rate


def scratch_root():
    """Use caller TMPDIR or the portable application cache, never a user path."""
    root = Path(os.environ.get("TMPDIR") or (Path.home() / ".cache/kuaishou-workflow"))
    root = root.expanduser()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _convert_audio(source, path):
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-af",
        "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-50dB,areverse,"
        "silenceremove=start_periods=1:start_duration=0.03:start_threshold=-50dB,areverse",
        "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(path),
    ], check=True, capture_output=True, timeout=60)
    return read_pcm(path)[1]


def _resolve_say_voice(voice):
    """macOS say silently falls back for unknown names; validate its real list."""
    if not isinstance(voice, str) or not voice:
        raise ValueError("Say voice 必须是明确的已安装声线名称")
    result = subprocess.run(["say", "-v", "?"], check=True, capture_output=True,
                            text=True, timeout=15)
    for line in result.stdout.splitlines():
        match = re.match(r"^(.*?)\s+[a-z]{2}_[A-Z]{2}\s+#", line)
        if match:
            name = match.group(1).strip()
            if voice == name or name.startswith(voice + " ("):
                return name
    raise ValueError("Say 声线未安装：" + repr(voice) + "；不会回退系统默认声线")


class SayNarration:
    """Real macOS say -> trimmed 24000Hz mono signed-16-bit PCM WAV."""
    provider = "say"

    def __call__(self, text, path, voice="Tingting", rate=230):
        actual_voice = _resolve_say_voice(voice)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="kw-say-", dir=str(scratch_root())) as temporary:
            source = Path(temporary) / "sentence.txt"
            aiff = Path(temporary) / "sentence.aiff"
            source.write_text(text, encoding="utf-8")
            subprocess.run(["say", "-v", actual_voice, "-r", str(rate), "-f", str(source), "-o", str(aiff)],
                           check=True, capture_output=True, timeout=60)
            return _convert_audio(aiff, path)


class AssetNarration:
    """Consume assets in manifest order; equal text never overwrites recordings."""
    provider = "assets"

    def __init__(self, manifest_path):
        self.manifest_path = Path(manifest_path).expanduser().resolve()
        manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("配音 manifest 必须是对象")
        self.assets = manifest.get("assets")
        self.voice = manifest.get("voice")
        if not isinstance(self.voice, str) or not self.voice.strip():
            raise ValueError("素材 manifest 必须声明真实 voice 声线，不能默认沿用旧声线")
        if not isinstance(self.assets, list) or not self.assets:
            raise ValueError("素材 manifest.assets 必须是非空有序列表")
        for entry in self.assets:
            if (not isinstance(entry, dict)
                    or not isinstance(entry.get("text"), str) or not entry["text"].strip()
                    or not isinstance(entry.get("wav"), str) or not entry["wav"]):
                raise ValueError("素材 manifest 每项必须有原文 text 和 WAV 路径 wav")
            if entry.get("voice", self.voice) != self.voice:
                raise ValueError("素材条目 voice 与 manifest 声线不符")
        self.voice_rate = manifest.get("voice_rate", manifest.get("rate"))
        self.asset_provider = manifest.get("provider")
        self.index = 0

    def __call__(self, text, path, voice="Tingting", rate=230):
        if voice != self.voice:
            raise ValueError("voice 与素材真实声线不符：" + repr(voice) + " != " + repr(self.voice))
        if self.index >= len(self.assets):
            raise ValueError("旁白素材已耗尽，缺少第 " + str(self.index + 1) + " 句：" + repr(text))
        entry = self.assets[self.index]
        if entry.get("text") != text:
            raise ValueError("素材旁白文本不一致（第 " + str(self.index + 1) + " 句）：" + repr(text))
        source = Path(entry["wav"]).expanduser()
        if not source.is_absolute():
            source = self.manifest_path.parent / source
        try:
            duration = read_pcm(source)[1]
        except (OSError, wave.Error, EOFError) as error:
            raise ValueError("旁白素材缺失或无效：" + repr(text) + " -> " + str(source)) from error
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, output)
        self.index += 1
        return duration


class EdgeNarration:
    """Optional Microsoft Edge TTS, using its own percentage speech rate."""
    provider = "edge"

    def __init__(self, rate="+8%"):
        if not isinstance(rate, str) or not re.fullmatch(r"[+-]\d+%", rate):
            raise ValueError("Edge rate 必须是有符号的整数百分比，例如 +8%")
        self.rate = rate
        self.voice_rate = rate

    def __call__(self, text, path, voice="zh-CN-XiaoxiaoNeural", rate=230):
        # The integer rate belongs to Say; Edge uses the configured percentage.
        if not isinstance(voice, str) or not re.fullmatch(r"[a-z]{2}-[A-Z]{2}-[A-Za-z0-9]+Neural", voice):
            raise ValueError("Edge voice 必须是明确的 Neural 声线标识，例如 zh-CN-XiaoxiaoNeural")
        try:
            edge_tts = importlib.import_module("edge_tts")
        except ImportError as error:
            raise RuntimeError("EdgeNarration 需要可选依赖 edge-tts；请安装 edge-tts 或项目 [edge] extra") from error
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="kw-edge-", dir=str(scratch_root())) as temporary:
            media = Path(temporary) / "sentence.mp3"
            try:
                communication = edge_tts.Communicate(text, voice=voice, rate=self.rate,
                                                     connect_timeout=10, receive_timeout=60)
                communication.save_sync(str(media))
                return _convert_audio(media, path)
            except Exception as error:
                raise RuntimeError("Edge 真实配音失败（" + str(voice) + "），未回退其他声线：" + str(error)) from error
