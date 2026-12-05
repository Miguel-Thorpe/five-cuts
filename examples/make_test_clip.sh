#!/usr/bin/env bash
# Makes a 14 second stand-in "take" (color bars, tone bursts with silent gaps)
# so the pipeline can be checked without a real recording.
set -euo pipefail
out="${1:-examples/test-take.mp4}"
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "testsrc2=size=960x540:rate=30:duration=14" \
  -f lavfi -i "sine=frequency=330:sample_rate=48000:duration=14" \
  -af "volume='if(between(t,0.5,3)+between(t,4.5,7.5)+between(t,9,12.5),0.5,0)':eval=frame" \
  -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p -c:a aac -b:a 128k "$out"
echo "wrote $out"
