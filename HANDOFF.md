# five-cuts handoff, 2026-12-10

## Where it stands

Version 0.2 on `main`. One raw take in, up to five hook-test cuts out, with offline word-level transcription, cuts on word timestamps and on silence the audio shows, frame-aligned cuts, captions, cold opens, an optional seam sound, an optional quality check and a test sheet.

- Tests: `python3 -m unittest discover -s tests` (26 tests, all pass).
- Real-footage proof: an iPhone roof clip with a synthetic voice, rendered end to end on 2026-12-10 (three variants: plain, auto cold open, named cold open). Numbers are in the commit message and the session notes.
- Review: Fable 5.2 and Codex Astra reviewed the same diff independently; every finding either was fixed and covered by a test, or is listed under "Open" below.

## What changed in 0.2

- `scripts/transcribe.py`: faster-whisper `small.en`, offline, word timestamps. Audio is decoded with ffmpeg, so PyAV versions never matter.
- `setup.sh --with transcribe` installs faster-whisper and downloads the model once (`FIVE_CUTS_MODEL` picks small.en, base.en or medium.en).
- `setup.sh --with NAME`, `--all`, `--deps`: sparse clones at the pinned commits in `upstream.lock.json`, with a disk floor (`FIVE_CUTS_DISK_FLOOR_GB`, default 25).
- Cuts follow Nate Herk's rule: a filler is dropped only with a pause on both sides; one that runs into the next word stays. Captions leave fillers out.
- Every cut snaps to the take's frame grid and is cut halfway between frames, so captions and lips stay on the voice across many cuts (60 cuts on a 1/90000 time base measured 0.0 ms drift; 0.1 drifted 2 seconds).
- Cuts use Whisper's own word times plus the silence the audio shows, so nothing spoken is ever cut. For captions and cold opens, a word Whisper stretched over a pause is trimmed to its sound; a word a pause splits in two is marked unsure, captioned across both pieces, and never starts or ends a cold open (Codex round 3 found the earlier punctuation rule could delete a word).
- `setup.sh --with video-director --deps` makes the project's `.venv` itself when transcribe has not.
- Cold opens: `"auto"` picks whole sentences; captions for the cold open show only its own words.
- Seam sound (`--sfx`): the finished mix is leveled again to -14 LUFS, -2 dBTP.
- Quality check: video-director's `qa_video.py` when installed; a stale report is never reused.
- `docs/EDITING-RULES.md`: the rules from Nate's playbook and Miguel's Dec 4 checklist, each marked five-cuts, QA or you.

## Open

- The quality check (video-director) and the earshot sound are not installed in this checkout: the Mac sat under the 25 GB disk floor on 2026-12-10, so `setup.sh` refused. Free disk, then run `bash setup.sh --all --deps` (every pinned tool; the minimum for QA and sound is `--with video-director --with earshot --deps`).
- Tested end to end only on a 21 s take with a synthetic voice (`examples/make_speech_clip.sh`): three cuts, QA exit 0 with no FAIL, -14.2 to -14.4 LUFS. The first real take is Miguel's recording on 2026-12-11.
- Silence is anything under `--noise-db` (-32 dBFS) for 0.45 s. A very quiet mic could have soft speech under that and lose it (Fable review, low). If a take sounds clipped, rerun with `--noise-db -40`; a later fix could set the threshold from the take's measured loudness.
- The repo is public since 2026-12-10 (Miguel: "just make it public"), so Josh uses it from his own Claude Code with the clone line in the README. No invites. History was rewritten before publishing so no commit carries a personal email; the pre-rewrite backup is `.git/backup-before-public-2026-12-10.bundle`.

## Next session

See `NEXT_SESSION_PROMPT.md`.
