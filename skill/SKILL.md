---
name: five-cuts
description: Use when the user pastes or points at a raw talking-head video and asks to edit it, cut it, make reels or shorts from it, or test hooks on it.
---

# five-cuts

One raw take in, five finished 9:16 cuts out. Same body, five hooks, so the five posts are a hook test. Status on 2026-12-04: the ffmpeg core is tested on a synthetic take only. No real recording has gone through it yet, and this skill file has not been pressure-tested.

## Steps

1. **Check the machine.** Run `bash setup.sh` in the kit folder. Stop and show the user anything MISSING. Never install a tool without their yes.
2. **Look at the take.** `ffprobe` for length, size and audio. Pull one frame per 5 seconds and view them: framing, light, anything behind the speaker that should not post.
3. **Get the words.** If `whisper` is present, transcribe to `.srt` and to word timings. If it is absent, say so: the cuts still work, but captions and cold opens need a transcript.
4. **Write five hooks.** One viewer, one point. Five different hook TYPES (story, private sentence, reframe, number, question), never five rewordings of one line. Each fact in a hook carries its source. Write them to `hooks.json` (shape in `examples/hooks.example.json`). Show the user the five hooks and wait for their yes or edits.
5. **Choose how each hook reaches the screen**, per variant:
   - on-screen text over the opening seconds (always available);
   - `cold_open`: a strong line from later in the body plays first (needs the transcript to find the span);
   - `hook_clip`: a hook the user recorded as its own take.
6. **Run the cut.**
   `python3 scripts/five_cuts.py --in <take> --hooks hooks.json --out out/<name> --series "<tag>" [--srt captions.srt]`
7. **Check every output before you call it done.** For each file: pull a frame at 1 second and one 1.5 seconds before the end, and view them. Text sits inside the safe zone and does not cover the face. Listen for a clipped first word: if the cut ate a word, rerun with `--pad 0.2` or a lower `--noise-db`.
8. **Optional finishing passes**, only with tools the user installed (`upstream.lock.json` says which are allowed): HyperFrames for animated captions and motion cards, ghost-editor for a styled reel, openfilm for hand edits on a timeline.
9. **Hand over** the five files, `manifest.json` and `ab-test.csv`. Never post or schedule anything yourself without the user's yes on the exact post.

## The test

Post one cut a day at the same hour. After 48 hours fill `ab-test.csv` from the platform: 3-second hold, average watch time, shares. Keep the hook type that held viewers, then test bodies and calls to action the same way, one change at a time.

## Do not

- Do not copy code from an upstream tool into this repository. Install it beside the kit.
- Do not use a tool marked "not used" in `upstream.lock.json`.
- Do not invent a statistic for a hook.
