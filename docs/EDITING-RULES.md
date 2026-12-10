# Editing rules for five-cuts

Two sources, restated in our words:

- **Nate Herk's notes**, from his public repo nateherkai/herk-edit-kit at commit 10511e5. His dislikes are written out in `docs/EDITING-PLAYBOOK.md` (the table of his notes at lines 27 to 38, captions at 99 to 107, sound at 109 to 117, lessons at 145 to 155) and in `.claude/skills/short-form-edit/references/quality-gates.md`. His Short GnFFcLnmWuQ repeats that table. His Short epWzsTTrEBQ is about prompting Claude, not editing; its one takeaway shapes how this file is written (below). Both were read from their captions on 2026-12-10.
- **Miguel's Dec 4 checklist**, `~/personal-socials/VIDEO-EDITING-AND-HOOK-RULES-2026-12-04.md`.

Nate's own advice on rules files: give the finish line and check once at the end, not after every step. So the rules below are outcomes, and the checks run once, after the five cuts are rendered.

Each rule says who keeps it: **five-cuts** (the script does it every time), **QA** (video-director's `qa_video.py` measures it after the render, when installed) or **you** (a look or a listen).

## Captions

| # | Rule | Who keeps it |
|---|---|---|
| 1 | 1 to 3 words a caption, split where a phrase or sentence ends, hard swap with no gap and no pop animation | five-cuts: `caption_cues`, `fill_gaps` |
| 2 | Every caption in the same dark box; never white text on a light background | five-cuts: `write_ass` (one style, dark box) |
| 3 | Never over the mouth or chin, above all in the first 2.5 seconds | you: look at the first 3 seconds; raise `--caption-y` toward 0.65 if they touch |
| 4 | A caption never runs ahead of the voice | five-cuts: each caption starts on its first word's timestamp |
| 5 | Text stays inside the safe zone: off the top strip, the bottom caption area and the right-side buttons; labels below the top 130 px | five-cuts: `SAFE_TOP`, `SAFE_BOTTOM`, call to action wrapped at 22 characters |

## Cuts and pacing

| # | Rule | Who keeps it |
|---|---|---|
| 6 | Cut between phrases, never inside one; drop a filler only where it stands alone | five-cuts: `--cut-mode words` cuts on word timestamps and on stretches the audio shows as silent; it drops um, uh, er, ah, hmm and mm only with a pause on both sides, and captions leave fillers out |
| 7 | Pauses between phrases about 0.2 seconds; a natural beat after a comma may run 0.2 to 0.4 | five-cuts: by words, pauses over 0.3 s close to 0.2 s (`--min-silence 0.3`, `--pad 0.1`) |
| 8 | Speech starts within 0.1 seconds; no intro card, no fade in | five-cuts: `HEAD_PAD` 0.08 s, no fade on the opening; the only ramp is a 4 ms de-click at splices inside the take, too short to hear |
| 9 | The file ends right after the last word, and the last word is never cut or faded | five-cuts: `TAIL_PAD` 0.25 s, since transcripts end a word 40 to 80 ms early |
| 10 | Never speed up the voice | five-cuts: no speed change anywhere |
| 11 | Cut in one pass at exact frames, so the lips stay on the voice | five-cuts: every cut snaps to the take's frame grid, the picture is cut halfway between frames and the sound at the same edges, and `build_body` trims every span in one filter graph (60 cuts measured: 0.0 ms drift) |
| 12 | Check lip sync on every cut against the raw take; a matching frame count is not proof | you: watch each cut at the joins |
| 13 | Never cut natural speech to hit a length; a repeated word for emphasis stays | you: read `transcript.txt` against the cut |
| 14 | Cut every sentence that does not move the one point | you: before the run, or with a shorter take |

## Hook and call to action

| # | Rule | Who keeps it |
|---|---|---|
| 15 | Hook in the first 3 seconds, with a specific reason to stay | five-cuts shows the hook text for 3.5 s; you pick the hook (`picking-viral-hooks` skill) |
| 16 | Never put a call to action on screen that you did not say | five-cuts: warns when most of the call to action is not in your last 15 seconds (`cta_said` in manifest.json) |
| 17 | Every number on screen can be explained from what the video showed | you |
| 18 | No vague teasing hooks and no logo bumper at the start | you |

## Sound

| # | Rule | Who keeps it |
|---|---|---|
| 19 | Master near -14 LUFS with true peak at or under -1.5 dBTP, measured on the finished file, not the WAV | five-cuts: loudnorm at -14 LUFS and -2 dBTP; QA measures the encoded file |
| 20 | No laser zaps, pitch-drop plops or sci-fi chirps, and never a whoosh on every cut | five-cuts: `--sfx` places one soft sound (a paper slide by default) only where the picture jumps |
| 21 | A sound follows a visible change, not every cut | five-cuts: only the cold-open seam and the hook-clip seam get one |
| 22 | Music, if any, sits about 11 dB under the voice | five-cuts adds no music; add it in CapCut at -11 dB |
| 23 | Never fade the last spoken word | five-cuts: the last piece never gets a ramp; inside splices get a 4 ms de-click only |

## Picture

| # | Rule | Who keeps it |
|---|---|---|
| 24 | A little contrast and a little saturation | five-cuts: `eq=contrast=1.06:saturation=1.12` |
| 25 | Face centered, close, eyes on the lens | you, when filming |
| 26 | No black or flat first frame, no one-frame flash, no frozen stretch | QA: frame 0, flashes and freeze checks |
| 27 | Every shot moves: no still images as B-roll, and never an AI-made still | you; five-cuts adds no B-roll |

## The check at the end

1. Run five-cuts. With video-director installed, each cut gets `qa/<variant>/report.md`, `hook_sheet.jpg` (the first 3 seconds, the muted-autoplay test) and `phone_sheet.jpg`. A FAIL prints under the cut's line.
2. Open each `hook_sheet.jpg`: is the hook readable, and do the captions stay off the mouth and chin?
3. Watch each cut once with sound, listening at the joins for a clipped word and watching the lips.
4. Read any `note:` line about the call to action.

AI "watch tests" make things up. Check every complaint on the real frames before changing anything.
