#!/usr/bin/env bash
# Checks what five-cuts needs and installs what you ask for.
# Outside tools go into vendor/ (git-ignored) at the full commit pinned in
# upstream.lock.json, as sparse partial clones that never download demo media.
#
#   bash setup.sh                       check only
#   bash setup.sh --with transcribe     offline transcription (faster-whisper in .venv)
#   bash setup.sh --with gaze           eyes on the lens (Mac only: Apple Vision + numpy)
#   bash setup.sh --with video-director --with herk-edit-kit
#   bash setup.sh --all                 the source of every tool in upstream.lock.json
#   bash setup.sh --all --deps          plus each tool's own dependencies, where it has a command
#
# Disk guard: an install is refused when it would leave less than
# FIVE_CUTS_DISK_FLOOR_GB (default 25) free on this disk.
set -euo pipefail
cd "$(dirname "$0")"

FLOOR_GB="${FIVE_CUTS_DISK_FLOOR_GB:-25}"
free_mb() { df -k . | awk 'NR==2 {printf "%d", $4/1000}'; }
room_for() { # needed_mb, what
  local free; free=$(free_mb)
  if [ $((free - $1)) -lt $((FLOOR_GB * 1000)) ]; then
    echo "DISK     refused $2: needs about $1 MB, $((free / 1000)) GB free, floor is $FLOOR_GB GB"
    return 1
  fi
}

ok=1
need() { # name, how to get it
  if command -v "$1" >/dev/null 2>&1; then echo "ok       $1"; else echo "MISSING  $1  ($2)"; ok=0; fi
}
need ffmpeg  "macOS: brew install ffmpeg"
need ffprobe "comes with ffmpeg"
need python3 "macOS: brew install python"
need git     "macOS: xcode-select --install"
opt() { if command -v "$1" >/dev/null 2>&1; then echo "ok       $1 (optional)"; else echo "absent   $1 (optional: $2)"; fi; }
opt uv      "brew install uv; needed for transcription and the quality check"
opt node    "needed by HyperFrames, openfilm and argo"
if [ -x .venv/bin/python ] && .venv/bin/python -c 'import faster_whisper' >/dev/null 2>&1; then echo "ok       faster_whisper (.venv)"; else echo "absent   faster_whisper (run bash setup.sh --with transcribe)"; fi
if [ -d "$HOME/.cache/huggingface/hub/models--Systran--faster-whisper-small.en/snapshots" ]; then echo "ok       small.en model (HF cache)"; else echo "absent   small.en model (HF cache)"; fi
opt earshot "sound effects for --sfx: bash setup.sh --with earshot --deps"
if [ -x build/gaze_landmarks ]; then echo "ok       gaze helper (build/)"; else echo "absent   gaze helper (Mac only: bash setup.sh --with gaze)"; fi
opt yt-dlp  "pull a reference video you have the right to use"
for d in vendor/*/; do [ -d "$d.git" ] && echo "vendor   $(basename "$d") at $(git -C "$d" rev-parse --short=12 HEAD)"; done 2>/dev/null || true
echo "disk     $(( $(free_mb) / 1000 )) GB free (floor $FLOOR_GB GB)"

wanted=()
deps=0
while [ $# -gt 0 ]; do
  case "$1" in
    --with) wanted+=("$2"); shift 2 ;;
    --all) while IFS= read -r n; do wanted+=("$n"); done < <(python3 -c 'import json; [print(u["name"]) for u in json.load(open("upstream.lock.json"))["upstreams"]]'); shift ;;
    --deps) deps=1; shift ;;
    *) echo "unknown flag: $1"; exit 2 ;;
  esac
done

for name in "${wanted[@]:-}"; do
  [ -z "$name" ] && continue
  if [ "$name" = transcribe ]; then
    command -v uv >/dev/null || { echo "MISSING uv"; exit 1; }
    if ! [ -x .venv/bin/python ] || ! .venv/bin/python -c 'import faster_whisper' >/dev/null 2>&1; then
      room_for 250 transcribe || continue
      [ -x .venv/bin/python ] || uv venv --python 3.12 .venv
      uv pip install --python .venv/bin/python 'faster-whisper==1.2.1'
    fi
    echo "ok       faster_whisper (.venv)"
    # The model is fetched once here; after that transcription never touches the network.
    model="${FIVE_CUTS_MODEL:-small.en}"
    case "$model" in small.en|base.en|medium.en) ;; *) echo "FIVE_CUTS_MODEL must be small.en, base.en or medium.en"; exit 2 ;; esac
    if ! .venv/bin/python -c "from faster_whisper import download_model; download_model('$model', local_files_only=True)" >/dev/null 2>&1; then
      need=500; [ "$model" = medium.en ] && need=1600
      room_for "$need" "$model model" || continue
      echo "download $model model (once)"
      .venv/bin/python -c "from faster_whisper import download_model; download_model('$model')" >/dev/null
    fi
    echo "ok       $model model (offline from now on)"
    continue
  fi
  if [ "$name" = gaze ]; then
    # Free and on the machine: Apple's Vision framework ships with macOS, numpy is small.
    [ "$(uname)" = Darwin ] || { echo "skip     gaze runs on a Mac only (Apple Vision)"; continue; }
    command -v xcrun >/dev/null || { echo "MISSING  xcrun (xcode-select --install)"; exit 1; }
    if ! [ -x .venv/bin/python ] || ! .venv/bin/python -c 'import numpy' >/dev/null 2>&1; then
      command -v uv >/dev/null || { echo "MISSING uv"; exit 1; }
      room_for 60 gaze || continue
      [ -x .venv/bin/python ] || uv venv --python 3.12 .venv
      uv pip install --python .venv/bin/python 'numpy>=1.26'
    fi
    mkdir -p build
    xcrun swiftc -O -o build/gaze_landmarks scripts/gaze_landmarks.swift
    echo "ok       gaze (Vision helper in build/, numpy in .venv)"
    continue
  fi
  row=$(python3 - "$name" <<'EOF'
import json, sys
for u in json.load(open("upstream.lock.json"))["upstreams"]:
    if u["name"] == sys.argv[1]:
        print("\x1f".join([u["repo"], u["commit"], u["license"], "\x1e".join(u["sparse"]),
                           u.get("deps") or "", str(u.get("deps_mb") or 0)]))
EOF
)
  [ -z "$row" ] && { echo "not in upstream.lock.json: $name"; exit 2; }
  IFS=$'\x1f' read -r repo commit license sparse depcmd depmb <<<"$row"
  dest="vendor/$name"
  if [ "$(git -C "$dest" rev-parse HEAD 2>/dev/null || true)" = "$commit" ]; then
    echo "ok       $name already at ${commit:0:12}"
  else
    room_for 150 "$name source" || continue
    echo "install  $name  ($repo at ${commit:0:12}, license: $license)"
    mkdir -p vendor
    if [ ! -d "$dest/.git" ]; then
      git clone --quiet --filter=blob:none --no-checkout "https://github.com/$repo.git" "$dest"
    fi
    printf '%s\n' "$sparse" | tr '\036' '\n' | git -C "$dest" sparse-checkout set --no-cone --stdin
    git -C "$dest" fetch --quiet --filter=blob:none origin "$commit" 2>/dev/null || true
    git -C "$dest" -c advice.detachedHead=false checkout --quiet "$commit"
    echo "         in $dest ($(du -sh "$dest" | cut -f1))"
  fi
  if [ "$deps" = 1 ] && [ -n "$depcmd" ]; then
    room_for "$depmb" "$name dependencies" || continue
    if [[ "$depcmd" == *".venv/bin/python"* ]] && ! [ -x .venv/bin/python ]; then
      # This step installs into the project's own Python, which only transcribe made before.
      command -v uv >/dev/null || { echo "MISSING uv"; exit 1; }
      uv venv --python 3.12 .venv
    fi
    echo "deps     $name: $depcmd"
    bash -c "$depcmd"
  fi
done

[ "$ok" = 1 ] && echo "ready: python3 scripts/five_cuts.py --help" || { echo "install the MISSING tools above"; exit 1; }
