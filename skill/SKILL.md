---
name: five-cuts
description: Use when the user pastes or points at a raw talking-head video and asks to edit it, cut it, make reels or shorts from it, or test hooks on it.
---

# five-cuts

One raw take in, five finished 9:16 cuts out. Same body, five hooks, so the five posts are a hook test. Status on 2026-12-10: transcription, word cuts, captions and cold opens are automatic and tested on real footage with a synthetic voice. No real spoken take has gone through it yet.

The finish line: five cuts the user would post as they are, each passing the check in step 7. Check once at the end, not after every step.

## Steps

1. **Check the machine.** Run `bash setup.sh` in the kit folder. Stop and show the user anything MISSING. If the transcriber is absent, `bash setup.sh --with transcribe` installs it (about 190 MB, no new model download when the Hugging Face cache already holds `small.en`). The script refuses any install that would leave the disk under 25 GB free; tell the user instead of forcing it. On a Mac, `bash setup.sh --with gaze` adds the free eye-contact step (Apple Vision plus numpy, no download when the transcriber is installed).
2. **Look at the take.** `ffprobe` for length, size and audio. Pull one frame per 5 seconds and view them: framing, light, anything behind the speaker that should not post.
3. **Get the words.** five-cuts transcribes on its own and writes `words.json` and `transcript.txt` to the output folder. Add the speaker's names and terms to `examples/vocab.txt` (or pass `--vocab`) before the run. Read `transcript.txt` once: a misheard word is a misspelled caption.
4. **Write five hooks.** One viewer, one point. Use the `picking-viral-hooks` skill when it is installed. Five different hook TYPES (story, private sentence, reframe, number, question), never five rewordings of one line. Each fact in a hook carries its source. Write them to `hooks.json` (shape in `examples/hooks.example.json`). Show the user the five hooks and wait for their yes or edits.
5. **Choose how each hook reaches the screen**, per variant:
   - on-screen text over the opening seconds (always available);
   - `cold_open_text`: the words of a strong line from later in the take, played first;
   - `cold_open: "auto"`: five-cuts picks a 2.5 to 7 second line from past the first 15 percent, preferring one with a number or a question;
   - `hook_clip`: a hook the user recorded as its own take.
   A call to action on screen must be something the speaker says at the end.
6. **Run the cut.**
   `python3 scripts/five_cuts.py --in <take> --hooks hooks.json --out out/<name> --series "<tag>"`
   Add `--sfx earshot` (or a .wav) for one soft sound where the picture jumps. Never ask for a sound on every cut.
   Add `--gaze` when the speaker read from a prompter or glanced at notes: it pulls small glances back to the lens and leaves blinks and deliberate look-aways alone. For a horizontal VSL that skips the cutter: `.venv/bin/python scripts/gaze.py --in <take> --out <file>`.
7. **Check every output once, at the end.**
   - With video-director installed, read each cut's QA line and `qa/<variant>/report.md`, and open `hook_sheet.jpg`. Fix every FAIL.
   - Without it, pull a frame at 1 second and one 1.5 seconds before the end, and view them.
   - Captions stay off the mouth and chin; if not, rerun with `--caption-y 0.65`.
   - Listen at the joins for a clipped word. If the cut ate one, rerun with `--pad 0.15`.
   - Act on any `note:` line about the call to action.
   - With `--gaze`, watch the eyes once at full size: no wobble, no smear at the lids. The `gaze:` line and `manifest.json` say how many frames moved. If the eyes still read low through the whole take, rerun with `--gaze-lift 0.03`; if anything looks wrong, rerun without `--gaze`.
   The full rule list, and who keeps each rule, is `docs/EDITING-RULES.md`.
8. **Optional finishing passes**, by hand, with the tools in `vendor/`: HyperFrames for motion-graphic cards, ghost-editor for the best take of each line, openfilm for a timeline fix or a music bed (about 11 dB under the voice).
9. **Hand over** the five files, `manifest.json` and `ab-test.csv`. Never post or schedule anything without the user's yes on the exact post.

## The test

Post one cut a day at the same hour. After 48 hours fill `ab-test.csv` from the platform: 3-second hold, average watch time, shares. Keep the hook type that held viewers, then test bodies and calls to action the same way, one change at a time.

## Do not

- Do not copy code from an outside tool into this repository. It stays in `vendor/`, installed by `setup.sh`.
- Do not invent a statistic for a hook or a number on screen.
- Do not speed up the voice, fade the last word or add a laser or zap sound.
