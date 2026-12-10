#!/usr/bin/env bash
set -euo pipefail
out="${1:-examples/speech-take.mp4}"
mkdir -p "$(dirname "$out")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
say -v Samantha -o "$tmp/a.aiff" 'Today I want to show you a simple way to get started.'
say -v Samantha -o "$tmp/b.aiff" 'Um, the first step is to write down what matters most to you.'
say -v Samantha -o "$tmp/c.aiff" 'In thirty days, you can build a habit that actually lasts.'
say -v Samantha -o "$tmp/d.aiff" 'What would change if you tried this with three friends?'
say -v Samantha -o "$tmp/e.aiff" 'Start today, and tell me what you discover along the way.'
if ! ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$tmp/a.aiff" | grep -qE '^[1-9][0-9]*\.'; then
  echo "macOS say produced no speech audio" >&2
  exit 1
fi
ffmpeg -hide_banner -loglevel error -y -i "$tmp/a.aiff" -i "$tmp/b.aiff" -i "$tmp/c.aiff" -i "$tmp/d.aiff" -i "$tmp/e.aiff" -f lavfi -i 'color=c=0x26354b:s=1920x1080:r=30' -filter_complex "[0:a]aresample=48000,apad=pad_dur=1.4[a];[1:a]aresample=48000,apad=pad_dur=1.4[b];[2:a]aresample=48000,apad=pad_dur=1.4[c];[3:a]aresample=48000,apad=pad_dur=1.4[d];[4:a]aresample=48000[e];[a][b][c][d][e]concat=n=5:v=0:a=1[aout]" -map 5:v -map '[aout]' -shortest -c:v libx264 -preset veryfast -crf 26 -c:a aac "$out"
echo "wrote $out"
