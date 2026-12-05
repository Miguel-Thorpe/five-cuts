# five-cuts

Paste one raw talking-head take into Claude Code. Get back five finished vertical cuts, each with a different hook, plus a sheet for testing which hook wins.

Working name. Status on 2026-12-04: version 0.1. The core is tested on a synthetic take. No real recording has gone through it yet.

## What works today

`scripts/five_cuts.py` needs only ffmpeg and Python 3:

| Step | What it does |
|---|---|
| Cut | Finds pauses longer than 0.45 seconds and removes them, keeping 0.12 seconds of air around each phrase |
| Frame | Crops to 1080 by 1920 at 30 frames a second |
| Grade | A light lift in contrast and saturation |
| Level | Loudness set to -14 LUFS |
| Hook | Burns each variant's hook on screen for the first 3.5 seconds, inside the platform safe zone |
| Series tag | Keeps a small tag on screen, for example "Day 1 of 180" |
| Call to action | Optional text over the last 4 seconds |
| Cold open | Optional: plays a chosen span of the body first |
| Recorded hook | Optional: puts a separately recorded hook take in front |
| Captions | Burns a `.srt` you supply |
| Test sheet | Writes `manifest.json` and `ab-test.csv`, one row per cut |

## What does not work yet

- **Captions and cold opens need a transcript.** The kit does not transcribe. Install Whisper, or export captions from your editor, and pass the file with `--srt`.
- **No motion graphics, B-roll, music or sound effects** in the core. Those come from the optional tools below.
- **No posting or scheduling.** The kit writes the test sheet. You post, or your scheduler does.
- The Claude skill in `skill/SKILL.md` has not been tested under pressure.

## Use it

```bash
bash setup.sh
```

```bash
python3 scripts/five_cuts.py --in my-take.mp4 --hooks examples/hooks.example.json --out out/day-1 --series "Day 1 of 180"
```

To use it from Claude Code, copy `skill/` to `~/.claude/skills/five-cuts/`, then paste a video and ask for an edit.

To check your install without a recording:

```bash
bash examples/make_test_clip.sh examples/test-take.mp4 && python3 scripts/five_cuts.py --in examples/test-take.mp4 --hooks examples/hooks.example.json --out out/test
```

## The tools it stands on

This kit installs other people's tools beside itself. It never copies their code. `upstream.lock.json` pins each one to a commit and records its license. Details and reasons are in `docs/UPSTREAMS-AND-LICENSES.md`.

| Tool | License | Role | Verdict |
|---|---|---|---|
| heygen-com/hyperframes | Apache-2.0 | Captions and motion graphics from HTML | Use |
| kurbaitaev/ghost-editor | MIT | Best take of each line, 19 reel styles | Use |
| nateherkai/herk-edit-kit | MIT | Transcript cuts, motion cards, editing playbook | Use |
| openfilm/openfilm | MIT | Live timeline editor for hand edits | Optional |
| lemomo-ai/lemo-opuscar | Custom | Film styles for launch and demo films | Optional, never bundled |
| OpenMontageInc/OpenMontage | AGPL-3.0 | Full production system | Not used |
| CristianOlivera1/openvid | PolyForm Noncommercial | Demo recorder | Not used |
| earshot, argo, explainroo, video-director | None published | Sound, demos, directing | Not used until licensed |

## License

Not chosen yet. Until a license file is added, all rights are reserved by the author.
