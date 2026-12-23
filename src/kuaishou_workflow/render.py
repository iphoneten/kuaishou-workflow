"""Original scene explainer: narration first, measured sentence timelines."""
import copy
import math
import shutil
import subprocess
import wave
from pathlib import Path

from .registry import APPROVED_VISUALS, load_visuals
from .fonts import get_font

CTA_BOX = (130, 684, 410, 720)
SUBTITLE_BOX = (18, 730, 522, 840)


def subtitle_layout(text, font_path=None):
    """Measure one short sentence in a fixed safe box before synthesis."""
    from PIL import Image, ImageDraw
    font = get_font(27, bold=True, font_path=font_path)
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    lines, line = [], ""
    for character in text:
        if character in "\r\n":
            if line:
                lines.append(line)
            line = ""
            continue
        candidate = line + character
        bounds = measure.textbbox((0, 0), candidate, font=font)
        if max(font.getlength(candidate), bounds[2] - bounds[0]) > 460 and line:
            lines.append(line)
            line = character
        else:
            line = candidate
    if line:
        lines.append(line)
    if not lines or len(lines) > 3:
        raise ValueError("字幕过长或为空，需要把旁白拆成短句")
    heights = []
    for line in lines:
        left, top, right, bottom = measure.textbbox((0, 0), line, font=font)
        if right - left > 460:
            raise ValueError("字幕字形过宽，需要拆成短句或更换中文字体")
        heights.append(bottom - top)
    gap = 7
    height = sum(heights) + gap * (len(lines) - 1)
    box = SUBTITLE_BOX
    if height > box[3] - box[1] - 10:
        raise ValueError("字幕高度过大，需要拆成短句或更换中文字体")
    y = box[1] + (box[3] - box[1] - height) / 2
    positions, text_boxes = [], []
    for line, height in zip(lines, heights):
        left, top, right, bottom = measure.textbbox((0, 0), line, font=font)
        x = 270 - (right - left) / 2 - left
        positions.append((x, y - top))
        text_boxes.append((x + left, y, x + right, y + height))
        y += height + gap
    if box[1] < CTA_BOX[3] + 8:
        raise ValueError("片尾 CTA 侵入字幕安全区")
    return {"lines": lines, "positions": positions, "text_boxes": text_boxes,
            "box": box, "font_size": 27}


def validate_story(story, supported_scenes):
    """Validate legacy story fields without requiring new citation/CLI metadata."""
    if not isinstance(story, dict):
        raise ValueError("story 必须是对象")
    result = copy.deepcopy(story)
    module_name = result.get("visuals_module")
    if not isinstance(module_name, str):
        raise ValueError("主题专属画面模块名必须是字符串")
    expected_theme = APPROVED_VISUALS.get(module_name)
    if expected_theme is None or result.get("visual_theme") != expected_theme:
        raise ValueError("主题与已审核的专属画面模块不匹配；不能复用其他题材的插画")
    for key in ("title", "slug"):
        if not isinstance(result.get(key), str) or not result[key].strip():
            raise ValueError("故事必须有非空 title 和 slug")
    shots = result.get("shots")
    if not isinstance(shots, list) or len(shots) < 2:
        raise ValueError("至少需要两个分镜")
    for shot in shots:
        if not isinstance(shot, dict):
            raise ValueError("每个分镜必须是对象")
        scene = shot.get("scene")
        if not isinstance(scene, str) or scene not in supported_scenes:
            raise ValueError("缺少主题专属画面: " + str(scene))
        if not isinstance(shot.get("headline"), str) or not shot["headline"].strip():
            raise ValueError("每镜必须有非空标题和旁白")
        sentences = shot.get("sentences")
        if (not isinstance(sentences, list) or not sentences
                or any(not isinstance(text, str) or not text.strip() for text in sentences)):
            raise ValueError("每镜旁白必须是非空短句字符串数组")
    if "关注我不迷路" not in shots[-1]["sentences"][-1]:
        raise ValueError("片尾必须保留关注我不迷路")
    return result


def source_credit(story, shot):
    """Attribute this video's facts without leaking another topic's credits."""
    if shot.get('source_note'):
        return shot['source_note']
    if not shot.get('sources'):
        return '关注我不迷路'
    ids = '/'.join(str(value) for value in shot['sources'])
    default = ('北京市消协 / 国家标准委' if story['visual_theme'] == 'down_jacket'
               else '央视网 / 人民网 / 行业资料')
    label = story.get('source_footer', default)
    return f'参考资料 {ids} · {label}'


def build_timeline(story, audio_lengths, fps=30):
    if len(audio_lengths) != len(story['shots']):
        raise ValueError('旁白数量与分镜不符')
    shots, cues, offset = [], [], 0.0
    for index, (shot, lengths) in enumerate(zip(story['shots'], audio_lengths)):
        if len(lengths) != len(shot['sentences']):
            raise ValueError('旁白数量与句子不符')
        cursor = offset + 0.12
        for text, length in zip(shot['sentences'], lengths):
            if not math.isfinite(length) or length <= 0:
                raise ValueError('无效旁白时长')
            cues.append(dict(text=text, start=cursor, end=cursor + length, shot=index))
            cursor += length + 0.10
        duration = math.ceil((cursor - offset + 0.28) * fps - 1e-8) / fps
        shots.append(dict(shot, start=offset, duration=duration, frames=round(duration * fps)))
        offset += duration
    return dict(shots=shots, cues=cues, fps=fps, total_seconds=offset)


def render_story(story, out, visuals=None, fps=30, size=(1080, 1920), rate=230, voice='Tingting',
                 synthesizer=None, font_path=None, watermark=''):
    import json
    import tempfile
    import numpy as np
    from functools import lru_cache
    from PIL import Image, ImageDraw
    from .fonts import get_font, using_font
    from .narration import SayNarration, read_pcm, scratch_root

    if not isinstance(story, dict):
        raise ValueError("story 必须是对象")
    if type(fps) is not int or fps <= 0:
        raise ValueError("fps 必须是正整数")
    if (not isinstance(size, (tuple, list)) or len(size) != 2
            or any(type(value) is not int or value <= 0 or value % 2 for value in size)
            or size[0] * 16 != size[1] * 9):
        raise ValueError("size 必须是两个正偶数整数的 9:16 竖屏尺寸（H.264 yuv420p）")
    size = tuple(size)
    if type(rate) is not int or not 100 <= rate <= 350:
        raise ValueError("rate 必须是 100..350 的整数（Say 词/分钟；Edge 使用适配器百分比速率）")
    if not isinstance(voice, str) or not voice.strip():
        raise ValueError("voice 必须声明真实的非空声线名称")
    if visuals is None:
        visuals = load_visuals(story.get("visuals_module"), story.get("visual_theme"))
    story = validate_story(story, set(visuals.SCENES))
    synthesize = synthesizer if synthesizer is not None else SayNarration()
    requested_out = Path(out).expanduser().absolute()
    out = requested_out.resolve()
    for base in (requested_out, out):
        for target in (base, base.with_suffix(".png"), base.with_suffix(".srt"), base.with_suffix(".json")):
            if target.exists() or target.is_symlink():
                raise FileExistsError("拒绝覆盖已有产物：" + str(target))
    out.parent.mkdir(parents=True, exist_ok=True)
    scratch = scratch_root()
    # Canonical 540x960 illustration canvas; ffmpeg scales once to output size.
    rw, rh = (540, 960)
    accent = story.get('accent', '#D87439')
    eyebrow_color = story.get('eyebrow_color', '#2D8192')

    @lru_cache(maxsize=32)
    def font(px, bold=False):
        return get_font(px, bold=bold)

    def stamp(seconds):
        ms = int(round(seconds * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f'{h:02}:{m:02}:{s:02},{ms:03}'

    with using_font(font_path) as chosen_font, tempfile.TemporaryDirectory(prefix='kw-render-', dir=str(scratch)) as tmp:
        tmp = Path(tmp)
        pending_video = tmp / "video.mp4"
        pending_cover = tmp / "cover.png"
        pending_subtitle = tmp / "subtitles.srt"
        pending_manifest = tmp / "manifest.json"
        layouts = {sentence: subtitle_layout(sentence)
                   for shot in story["shots"] for sentence in shot["sentences"]}
        title_sizes = []
        for shot in story["shots"]:
            px = 44
            while font(px, True).getlength(shot["headline"]) > 480 and px > 26:
                px -= 2
            if font(px, True).getlength(shot["headline"]) > 480:
                raise ValueError("标题 headline 过长，请缩短而非裁切：" + shot["headline"])
            title_sizes.append(px)
        lengths, waves = [], []
        for si, shot in enumerate(story['shots']):
            row, samples = [], []
            for ci, sentence in enumerate(shot['sentences']):
                wav_path = tmp / f'{si}_{ci}.wav'
                synthesize(sentence, wav_path, voice=voice, rate=rate)
                pcm, measured_seconds = read_pcm(wav_path)
                row.append(measured_seconds)
                samples.append(pcm)
            lengths.append(row)
            waves.extend(samples)
            print(f'配音 {si+1}/{len(story["shots"])}: {sum(row):.2f}s', flush=True)
        timeline = build_timeline(story, lengths, fps=fps)
        total = timeline['total_seconds']
        sr = 24000
        narration = np.zeros(math.ceil(total * sr), dtype=np.float64)
        for cue, samples in zip(timeline['cues'], waves):
            begin = round(cue['start'] * sr)
            narration[begin:begin+len(samples)] += samples.astype(np.float64) / 32768
        peak = max(0.001, float(np.abs(narration).max()))
        narration *= min(2.5, 0.84 / peak)
        # Quiet original instrumental bed, with a distinct rhythmic envelope.
        t = np.arange(len(narration)) / sr
        bed = np.zeros_like(t)
        for k, hz in enumerate((110.0, 146.83, 164.81)):
            bed += 0.003 * np.sin(2*np.pi*hz*t) * (0.6+0.4*np.sin(2*np.pi*0.18*t+k))
        bed *= np.minimum(1, t/0.6) * np.minimum(1, (total-t)/0.8)
        mixed = np.clip(narration + bed, -0.98, 0.98)
        audio = tmp / 'mix.wav'
        with wave.open(str(audio), 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sr)
            wav.writeframes((mixed*32767).astype('<i2').tobytes())

        subtitles = '\n\n'.join(f'{i+1}\n{stamp(c["start"])} --> {stamp(c["end"])}\n{c["text"]}'
                                  for i, c in enumerate(timeline['cues'])) + '\n'
        pending_subtitle.write_text(subtitles, encoding='utf-8')
        cmd = ['ffmpeg','-n','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24',
               '-s',f'{rw}x{rh}','-r',str(fps),'-i','pipe:0','-i',str(audio),
               '-vf',f'scale={size[0]}:{size[1]}:flags=lanczos','-c:v','libx264',
               '-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-c:a','aac',
               '-b:a','128k','-t',str(total),'-movflags','+faststart',str(pending_video)]
        cover = out.with_suffix('.png')
        err_path = tmp / 'ffmpeg.log'
        with err_path.open('wb') as err:
            process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err)
            assert process.stdin is not None
            try:
                for si, shot in enumerate(timeline['shots']):
                    cues = [c for c in timeline['cues'] if c['shot'] == si]
                    overlay = Image.new('RGBA', (rw, rh), (0,0,0,0))
                    draw = ImageDraw.Draw(overlay)
                    draw.text((28,35),shot.get('eyebrow','生活里的为什么'),font=font(17),fill=eyebrow_color)
                    title_px = title_sizes[si]
                    draw.text((28,73),shot['headline'],font=font(title_px,True),fill='#172A2E')
                    draw.line((28,139,95,139),fill=accent,width=4)
                    if watermark:
                        draw.text((28,875),watermark,font=font(13),fill='#75817E')
                    draw.text((28,900),'原创动画示意 · AI配音',font=font(11),fill='#75817E')
                    draw.text((28,928),source_credit(story, shot),font=font(10),fill='#75817E')
                    for frame in range(shot['frames']):
                        now = shot['start'] + frame/fps
                        p = frame/max(1,shot['frames']-1)
                        image = visuals.render_scene(shot['scene'],p,(rw,rh)).convert('RGBA')
                        image = Image.alpha_composite(image,overlay)
                        d = ImageDraw.Draw(image)
                        cue = next((c for c in cues if c['start'] <= now < c['end']), None)
                        if cue:
                            layout = layouts[cue["text"]]
                            d.rounded_rectangle(layout["box"], radius=13, fill="#172A2E")
                            for line, position in zip(layout["lines"], layout["positions"]):
                                d.text(position, line, font=font(27, True), fill="#FFFFFF")
                        if si == len(timeline['shots'])-1:
                            d.rounded_rectangle(CTA_BOX,radius=18,fill=accent)
                            d.text((270,690),'关注我不迷路',font=font(24,True),anchor='mt',fill='#FFFFFF')
                        d.line((28,861,512,861),fill='#D5D9D0',width=3)
                        d.line((28,861,28+484*now/total,861),fill=accent,width=3)
                        rgb = image.convert('RGB')
                        if si == 0 and frame == 0:
                            rgb.resize(size,Image.Resampling.LANCZOS).save(pending_cover)
                        process.stdin.write(rgb.tobytes())
                    print(f'画面 {si+1}/{len(timeline["shots"])}: {shot["scene"]}',flush=True)
                process.stdin.close()
                process.wait(timeout=180)
            except BaseException as failure:
                if process.poll() is None:
                    process.kill()
                process.wait()
                try:
                    process.stdin.close()
                except OSError:
                    pass
                err.flush()
                if isinstance(failure, (BrokenPipeError, OSError, subprocess.TimeoutExpired)):
                    detail = err_path.read_text(encoding="utf-8", errors="replace").strip()
                    raise RuntimeError("ffmpeg 管道编码失败：" + (detail or str(failure))) from failure
                raise
        if process.returncode:
            raise RuntimeError(err_path.read_text())
        manifest = dict(video=str(out),cover=str(cover),subtitle=str(out.with_suffix('.srt')),title=story['title'],
                        caption=story.get('caption',''),closing='关注我不迷路',
                        published=False,voice=voice,rate=rate,dimensions=list(size),
                        narration_provider=getattr(synthesize, "provider", "custom"),
                        voice_rate=getattr(synthesize, "voice_rate", rate),
                        font_path=str(chosen_font),watermark=watermark,
                        audio_peak=float(np.abs(mixed).max()),story=story,timeline=timeline)
        pending_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        created = []
        try:
            for source, target in ((pending_cover, cover), (pending_subtitle, out.with_suffix(".srt")),
                                   (pending_video, out), (pending_manifest, out.with_suffix(".json"))):
                with target.open("xb") as destination:
                    created.append(target)
                    with source.open("rb") as content:
                        shutil.copyfileobj(content, destination)
        except BaseException:
            for target in created:
                target.unlink()
            raise
        return manifest
