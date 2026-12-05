#!/usr/bin/env bash
# Checks what five-cuts needs and tells you what is missing.
# It installs nothing unless you pass a flag. Upstream tools go into vendor/
# (git-ignored) at the commit pinned in upstream.lock.json.
#
#   bash setup.sh                    check only
#   bash setup.sh --with hyperframes --with ghost-editor
set -euo pipefail
cd "$(dirname "$0")"

ok=1
need() { # name, how to get it
  if command -v "$1" >/dev/null 2>&1; then echo "ok       $1"; else echo "MISSING  $1  ($2)"; ok=0; fi
}
need ffmpeg  "macOS: brew install ffmpeg"
need ffprobe "comes with ffmpeg"
need python3 "macOS: brew install python"
opt() { if command -v "$1" >/dev/null 2>&1; then echo "ok       $1 (optional)"; else echo "absent   $1 (optional: $2)"; fi; }
opt node    "needed by HyperFrames and openfilm"
opt whisper "captions and cold opens need a transcript: pip install openai-whisper"
opt yt-dlp  "pull a reference video you have the right to use"

wanted=()
while [ $# -gt 0 ]; do
  case "$1" in
    --with) wanted+=("$2"); shift 2 ;;
    *) echo "unknown flag: $1"; exit 2 ;;
  esac
done

for name in "${wanted[@]:-}"; do
  [ -z "$name" ] && continue
  row=$(python3 - "$name" <<'EOF'
import json, sys
for u in json.load(open("upstream.lock.json"))["upstreams"]:
    if u["name"] == sys.argv[1]:
        print("|".join([u["repo"], u["commit"], u["license"], u["status"]]))
EOF
)
  [ -z "$row" ] && { echo "not in upstream.lock.json: $name"; exit 2; }
  IFS='|' read -r repo commit license status <<<"$row"
  case "$status" in not\ used*) echo "skipped  $name: $status"; continue ;; esac
  echo "install  $name  ($repo at $commit, license: $license)"
  mkdir -p vendor
  [ -d "vendor/$name/.git" ] || git clone --quiet "https://github.com/$repo.git" "vendor/$name"
  git -C "vendor/$name" fetch --quiet origin
  git -C "vendor/$name" checkout --quiet "$commit"
  echo "         in vendor/$name. Follow its own README to finish its setup."
done

[ "$ok" = 1 ] && echo "ready: python3 scripts/five_cuts.py --help" || { echo "install what is MISSING, then run this again"; exit 1; }
