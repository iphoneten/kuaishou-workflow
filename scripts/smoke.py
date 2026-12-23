#!/usr/bin/env python3
"""Offline technical video smoke: real encoding, explicit test audio, no publishing."""
import argparse
import contextlib
import json
from pathlib import Path
import sys
import wave

import numpy as np

from kuaishou_workflow.render import render_story
from kuaishou_workflow.workflow import run_story

ROOT = Path(__file__).resolve().parents[1]


def test_tone(text, path, voice, rate):
    """Deterministic test signal, intentionally NOT speech or a named person."""
    sample_rate = 24000
    t = np.arange(round(sample_rate * 0.45)) / sample_rate
    envelope = np.minimum(1, t / 0.04) * np.minimum(1, (0.45 - t) / 0.04)
    samples = 0.08 * np.sin(2 * np.pi * 330 * t) * envelope
    with wave.open(str(path), 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes((samples * 32767).astype('<i2').tobytes())
    return len(t) / sample_rate


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', default='runs/offline-smoke')
    args = parser.parse_args(argv)
    story = json.loads((ROOT / 'examples/minimal-logistics.json').read_text(encoding='utf-8'))
    story['title'] = '离线技术链路测试'
    story['slug'] = 'offline-technical-smoke'
    story['caption'] = '仅技术烟测：测试音轨，不是语音配音；未发布。'

    def renderer(story, out, **options):
        options['synthesizer'] = test_tone
        return render_story(story, out, **options)

    with contextlib.redirect_stdout(sys.stderr):
        job = run_story(story, args.output_dir, renderer=renderer,
                        voice='test-tone-not-speech', fps=4, size=(270, 480))
    root = Path(args.output_dir).expanduser().resolve()
    qa = json.loads((root / 'qa/verification.json').read_text(encoding='utf-8'))
    print(json.dumps({'job_dir': str(root), 'state': job['state'], 'published': job['published'],
                      'technical_passed': qa['technical_passed'], 'frames': qa['frames'],
                      'audio_mode': 'test-tone-not-speech'}, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
