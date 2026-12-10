#!/usr/bin/env python3
"""Offline word transcription for five-cuts."""
import argparse
import json
import subprocess
import time
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel


def load_audio(path):
    # Decode with ffmpeg (already required by five-cuts) to 16 kHz mono float32,
    # so the transcriber never depends on the PyAV version.
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(path), '-vn', '-ac', '1',
                          '-ar', '16000', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('media')
    parser.add_argument('--out', required=True)
    parser.add_argument('--model', choices=('small.en', 'base.en', 'medium.en'), default='small.en')
    parser.add_argument('--vocab', default=str(Path(__file__).resolve().parent.parent / 'examples' / 'vocab.txt'))
    args = parser.parse_args()
    started = time.monotonic()
    vocab = Path(args.vocab)
    terms = vocab.read_text(encoding='utf-8').splitlines() if vocab.exists() else []
    prompt = 'Umm, so, uh, I was, like, thinking... hmm. ' + ', '.join(t for t in terms if t.strip())
    try:
        # Offline by design: setup.sh fetches the model once, and nothing is sent anywhere.
        model = WhisperModel(args.model, device='cpu', compute_type='int8', local_files_only=True)
    except Exception as err:
        raise SystemExit(f'the {args.model} model is not on this Mac yet: run '
                         f'FIVE_CUTS_MODEL={args.model} bash setup.sh --with transcribe '
                         f'({type(err).__name__})')
    stream, info = model.transcribe(load_audio(args.media), vad_filter=True, word_timestamps=True,
                                    initial_prompt=prompt)
    segments = []
    words = []
    for segment in stream:
        segments.append({'text': segment.text, 'start': segment.start, 'end': segment.end})
        for word in segment.words or []:
            words.append({'w': word.word.strip(), 'start': word.start, 'end': word.end,
                          'p': word.probability})
    result = {'engine': 'faster-whisper', 'model': args.model, 'language': info.language,
              'duration': info.duration, 'seconds_taken': round(time.monotonic()-started, 2),
              'words': words, 'segments': segments}
    Path(args.out).write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(f"transcribed {len(words)} words in {result['seconds_taken']}s")


if __name__ == '__main__':
    main()
