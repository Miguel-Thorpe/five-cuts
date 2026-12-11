# Outside tools

Every tool below is pinned to a full commit in `upstream.lock.json`. `bash setup.sh --all` installs each into `vendor/` (git-ignored) as a sparse partial clone that skips its demo videos and test media; `--deps` adds a tool's own dependencies where it has a one-line install. The script refuses any install that would leave the disk under 25 GB free (`FIVE_CUTS_DISK_FLOOR_GB` changes the floor).

Licenses were read from each repository at the pinned commit on 2026-12-10. Miguel ruled the same day that the licenses do not block using these tools internally. Two of them still carry conditions worth knowing:

- **OpenMontage is AGPL-3.0.** Using it inside the agency is fine. Code copied out of it into something that is distributed or offered to others over a network has to be shared under the AGPL too. five-cuts never copies its code; it only reads it from `vendor/`.
- **openvid is PolyForm Noncommercial.** Its license does not allow commercial use. Miguel has accepted that.

## The tools

Status: **Wired** means five-cuts calls it; **By hand** means `setup.sh` installs it for use outside five-cuts; **Reference** means its rules were read and folded in. On 2026-12-10 none is installed in Miguel's checkout yet: the Mac had 22 GB free, under the 25 GB floor, so `setup.sh` refused. The install itself was tested in a scratch copy (herk-edit-kit and video-director, with `FIVE_CUTS_DISK_FLOOR_GB=5`).

| Tool | Commit | License | Status | What it is for here |
|---|---|---|---|---|
| win4r/video-director | 4ea7a14 | MIT | Wired | `qa_video.py` measures every finished cut; five-cuts writes the verdict to `manifest.json`. Needs numpy and Pillow in `.venv` (`--deps`, about 15 MB) |
| nateherkai/herk-edit-kit | 10511e5 | MIT, plus a use-permission note | Wired | Nate Herk's editing playbook; its rules are in `docs/EDITING-RULES.md` and set the caption style and pacing |
| Leonxlnx/earshot | 7a7f7c5 | MIT | Wired | `--sfx earshot` renders one soft paper slide for the seams. Installs with `uv tool install` from GitHub (the PyPI name belongs to another project); about 350 MB. The earshot call is untested until installed |
| heygen-com/hyperframes | f78cea8 | Apache-2.0 | By hand | Motion-graphic cards and animated captions rendered from HTML, by hand. Dependencies about 800 MB |
| kurbaitaev/ghost-editor | 68584c7 | MIT | By hand | Picks the best take of each line when a take has several tries; 19 reel styles. Needs an Apple silicon Mac. Its optional B-roll check sends frames to Google |
| openfilm/openfilm | a097e44 | MIT | By hand | Timeline editor for a hand fix or a music bed, with free CC0 music search |
| OpenMontageInc/OpenMontage | ba0f204 | AGPL-3.0 | By hand | Reference reading: its talking-head prompts, silence cutter, reframe and visual QA. Its own setup needs Node 24.22.1 or newer (this Mac has 24.15.0) |
| CristianOlivera1/openvid | 3cf6c8a | PolyForm Noncommercial 1.0.0 | By hand | Browser app for product-demo recordings, by hand. Needs pnpm |
| shreyaskarnik/argo | 5f71549 | MIT | By hand | Playwright scripts to product-demo videos with a 9:16 export, by hand |
| lemomo-ai/lemo-opuscar | 439b98a | Mixed: MIT code, CC BY-NC docs, CC BY films | Reference | Code-made film styles; its DIRECTOR.md sound and rhythm rules. Nothing in it edits a talking-head take |
| vincentsch/explainroo | 5dbd3af | MIT | Reference | Makes faceless explainers from nothing, not edits of a take |

## Transcription

five-cuts transcribes with faster-whisper 1.2.1 (`small.en`, CTranslate2), installed by `bash setup.sh --with transcribe` into `.venv`. It was picked over the others on 2026-12-10:

| Option | Why not |
|---|---|
| mlx-whisper | Pulls a torch environment of about 1.1 to 1.3 GB on a disk that was at its floor |
| whisper.cpp | A new model download plus Homebrew build tools; faster-whisper reuses the `small.en` model already cached |
| WhisperX | Torch again, for word alignment faster-whisper already gives |
| FreeFlow | A dictation app that sends audio to a cloud service. Its one good idea, a custom word list, is in `examples/vocab.txt` |

## Gaze correction

`--gaze` uses no outside tool. Apple's Vision framework, part of macOS, finds the eyes (`scripts/gaze_landmarks.swift`, compiled on the Mac by `bash setup.sh --with gaze` or on first use), and numpy (BSD-3-Clause, already in `.venv` with the transcriber) moves them. It was picked over the open-source options on 2026-12-11:

| Option | Why not |
|---|---|
| MediaPipe Face Landmarker | About 250 MB of packages on a disk under its 25 GB floor; Vision is already on every Mac |
| GazeFix | Built on MediaPipe and OpenCV: the same disk cost |
| eye-contact-cnn, gaze-correction-cam | On the 2026-12-10 candidate list; not tried once Vision covered the need |
| Descript Eye Contact, NVIDIA Broadcast | Descript's is a paid-plan feature inside its own editor; NVIDIA's needs an NVIDIA RTX card on Windows |

