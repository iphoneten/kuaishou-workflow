"""Technical checks are separate from visual review and listening."""
from datetime import datetime, timezone
from fractions import Fraction
import math
from pathlib import Path
import re
import subprocess

from .storage import sha256_file, write_json


def _run(arguments, *, binary=False, timeout=180):
    try:
        result = subprocess.run(['ffmpeg', '-v', 'error', '-xerror'] + arguments,
                                capture_output=True, text=not binary, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError('视频核验所需ffmpeg不可用或超时') from error
    if result.returncode:
        raise ValueError('视频或音频无法完整解码')
    return result.stdout


def _header(text, key):
    match = re.search(r'^#' + re.escape(key) + r'\s+0:\s*(.+)$', text, re.M)
    if not match:
        raise ValueError('视频探测缺少字段: ' + key)
    return match.group(1).strip()


def verify_video(manifest, output_dir):
    import numpy as np
    from PIL import Image, ImageDraw

    video = Path(manifest['video']).expanduser().resolve()
    before = sha256_file(video)
    decoded = _run(['-i', str(video), '-map', '0:v:0', '-f', 'framehash', '-'])
    dimensions = [int(value) for value in _header(decoded, 'dimensions').split('x')]
    frame_rows = [line.split(',') for line in decoded.splitlines() if line and not line.startswith('#')]
    if not frame_rows:
        raise ValueError('视频没有有效帧')
    timebase = Fraction(_header(decoded, 'tb'))
    fps = float(1 / timebase)
    frame_count = len(frame_rows)
    seconds = float(max(int(row[2]) + int(row[3]) for row in frame_rows) * timebase)
    expected = manifest['timeline']
    total = expected['total_seconds']
    if not isinstance(total, (int, float)) or not math.isfinite(total) or not 0 < total <= 600:
        raise ValueError('视频时长必须在0..600秒内')
    if dimensions != list(manifest['dimensions']) or abs(fps - expected['fps']) > 0.01:
        raise ValueError('视频尺寸或帧率与清单不符')
    if frame_count != round(total * expected['fps']) or abs(seconds - total) > 0.1:
        raise ValueError('视频帧数或时长与清单不符')
    original_video = _run(['-i', str(video), '-map', '0:v:0', '-c:v', 'copy', '-f', 'framehash', '-'])
    original_audio = _run(['-i', str(video), '-map', '0:a:0', '-c:a', 'copy', '-f', 'framehash', '-'])
    video_codec, audio_codec = _header(original_video, 'codec_id'), _header(original_audio, 'codec_id')
    if video_codec != 'h264' or audio_codec != 'aac':
        raise ValueError('视频必须使用H.264和AAC')
    raw_audio = _run(['-i', str(video), '-map', '0:a:0', '-ar', '24000', '-ac', '1',
                      '-f', 's16le', '-'], binary=True)
    samples = np.frombuffer(raw_audio, dtype='<i2').astype(np.float64) / 32768.0
    if not samples.size or abs(samples.size / 24000 - total) > 0.25:
        raise ValueError('音频为空或音视频时长不一致')
    peak = float(np.abs(samples).max())
    if not 0.001 < peak < 0.995:
        raise ValueError('音频无有效信号或存在削波风险')
    cues = expected['cues']
    if not isinstance(cues, list) or not cues:
        raise ValueError('镜头时间轴缺少旁白')
    previous_end = 0.0
    for cue in cues:
        index = cue.get('shot')
        if type(index) is not int or not 0 <= index < len(expected['shots']):
            raise ValueError('镜头时间轴引用无效镜头')
        shot = expected['shots'][index]
        start, end = cue.get('start'), cue.get('end')
        if (not isinstance(start, (int, float)) or not isinstance(end, (int, float))
                or not math.isfinite(start) or not math.isfinite(end)
                or start < previous_end - 0.001 or not 0 <= start < end <= total + 0.001
                or start < shot['start'] - 0.001 or end > shot['start'] + shot['duration'] + 0.001):
            raise ValueError('字幕超出对应镜头时间或时间轴无效')
        previous_end = end

    def stamp(seconds):
        value = round(seconds * 1000)
        hours, value = divmod(value, 3600000)
        minutes, value = divmod(value, 60000)
        seconds, milliseconds = divmod(value, 1000)
        return f'{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}'

    subtitle = Path(manifest.get('subtitle', str(video.with_suffix('.srt'))))
    expected_subtitles = '\n\n'.join(
        f'{index + 1}\n{stamp(cue["start"])} --> {stamp(cue["end"])}\n{cue["text"]}'
        for index, cue in enumerate(cues))
    if subtitle.read_text(encoding='utf-8').strip() != expected_subtitles:
        raise ValueError('字幕文本或时间轴与本条清单不一致')
    cue_audio = []
    for index, cue in enumerate(cues):
        values = samples[round(cue['start'] * 24000):round(cue['end'] * 24000)]
        rms = float(np.sqrt(np.mean(values ** 2))) if values.size else 0.0
        if rms < 0.005:
            raise ValueError('第' + str(index + 1) + '句音频信号异常')
        cue_audio.append({'index': index, 'text': cue['text'], 'rms': rms})
    cover = Path(manifest['cover'])
    with Image.open(cover) as source:
        cover_image = source.convert('RGB')
        if list(cover_image.size) != dimensions:
            raise ValueError('封面尺寸与清单不符')
        pixels = np.asarray(cover_image)
        black_ratio = float(np.all(pixels < 20, axis=2).mean())
        if black_ratio > 0.8:
            raise ValueError('封面接近全黑')
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    timestamps = [0.0] + [shot['start'] + shot['duration'] / 2 for shot in expected['shots']]
    timestamps.append(max(0, total - 1 / fps))
    frames = []
    for index, timestamp in enumerate(timestamps):
        frame = output / ('frame-' + str(index).zfill(2) + '.png')
        _run(['-y', '-ss', str(timestamp), '-i', str(video), '-frames:v', '1', str(frame)], timeout=45)
        frames.append(frame)
    thumb = (180, 320)
    columns = min(4, len(frames))
    rows = math.ceil(len(frames) / columns)
    sheet = Image.new('RGB', (columns * thumb[0], rows * (thumb[1] + 24)), '#EEEEEE')
    drawing = ImageDraw.Draw(sheet)
    for index, frame in enumerate(frames):
        with Image.open(frame) as source:
            image = source.convert('RGB').resize(thumb, Image.Resampling.LANCZOS)
        x, y = index % columns * thumb[0], index // columns * (thumb[1] + 24)
        sheet.paste(image, (x, y))
        drawing.text((x + 4, y + thumb[1] + 4), f'{index}: {timestamps[index]:.2f}s', fill='black')
    contact_sheet = output / 'contact-sheet.jpg'
    sheet.save(contact_sheet, quality=90)
    if sha256_file(video) != before:
        raise ValueError('视频在核验过程中发生变化')
    report = {
        'schema_version': 1, 'technical_passed': True,
        'verified_at': datetime.now(timezone.utc).isoformat(),
        'video_sha256': before, 'frames': frame_count, 'fps': fps,
        'seconds': seconds, 'dimensions': dimensions,
        'video_codec': video_codec, 'audio_codec': audio_codec,
        'decoded_audio_peak': peak, 'cue_audio': cue_audio,
        'cover_black_ratio': black_ratio,
        'frames_for_review': [str(path) for path in frames],
        'contact_sheet': str(contact_sheet),
        'human_checks': {'visual': 'pending', 'listening': 'pending', 'facts': 'pending'},
        'limitations': ['技术核验不等于完整试听或事实核查；抽帧须另行人工审查。'],
    }
    write_json(output / 'verification.json', report)
    return report
