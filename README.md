# five-cuts

Paste one raw talking-head take into Claude Code. Get back five finished vertical cuts, each with a different hook, plus a sheet for testing which hook wins.

Working name. Status on 2026-12-11: version 0.3. Transcription, word-level cuts, captions and cold opens are automatic and run offline. New in 0.3: optional gaze correction (`--gaze`), free and on the Mac. Tested on real iPhone footage with a synthetic voice over it. No real spoken take has gone through it yet; the first was recorded on 2026-12-11.

## What works today

`scripts/five_cuts.py` needs ffmpeg and Python 3. Transcription adds a small local model: `bash setup.sh --with transcribe` downloads it once (about 480 MB), and after that nothing goes over the network. If transcription fails, the cut falls back to silence detection and says so.

| Step | What it does |
|---|---|
| Transcribe | faster-whisper `small.en`, on this Mac, offline and free, with a time for every word. Your own names and terms in `examples/vocab.txt` help it spell them |
| Cut | By words and by what the audio shows as silent: closes pauses over 0.3 seconds to about 0.2, drops um, uh, er, ah, hmm and mm only where a pause sits on both sides (one that runs into the next word stays, so no word gets clipped), starts within 0.1 seconds of the first word and leaves the last word room to finish. Every cut lands on a frame edge, so the lips stay on the voice. Without a transcript it falls back to silence detection |
| Frame | Crops to 1080 by 1920 at 30 frames a second |
| Eye contact | Optional `--gaze` (Mac only, free, nothing leaves the machine): Apple's Vision framework finds both eyes in every frame and pulls small glances (at notes, the prompter, a second screen) back to the lens. Blinks, the natural flicker of the eyes and big deliberate look-aways are left alone. Only the picture changes; the sound and every frame's timing stay. Off by default |
| Grade | A light lift in contrast and saturation |
| Level | -14 LUFS, true peak at or under -1.5 dBTP on the finished file |
| Captions | Automatic: 1 to 3 words, split where a phrase ends, fillers left out, in one dark box, hard swap, wrapped to stay inside the safe zone. `--caption-y` moves them if they touch the mouth or chin |
| Hook | Burns each variant's hook on screen for the first 3.5 seconds |
| Cold open | Plays a line from later in the take first: give the words (`cold_open_text`) or let it pick whole sentences (`"auto"`). Its captions show only its own words |
| Recorded hook | Optional: puts a separately recorded hook take in front, transcribed and captioned too |
| Series tag | Keeps a small tag on screen, for example "Day 1 of 180" |
| Call to action | Optional text over the last 4 seconds; a note prints when it is not something you say at the end |
| Sound | Optional `--sfx`: one soft sound where the picture jumps, never on every cut; the mix is leveled again after the sound goes in |
| Quality check | With video-director installed: measures every cut (first frame, flashes, freezes, loudness, true peak) and writes the verdict to `manifest.json` |
| Test sheet | Writes `manifest.json` and `ab-test.csv`, one row per cut |

The editing rules behind these numbers, from Nate Herk's playbook and the Dec 4 checklist, are in `docs/EDITING-RULES.md`.

## What does not work yet

- **No real spoken take tested.** The first real recording is the real test.
- **Gaze correction is tested on a still photo with simulated glances, not on a real take yet.** Watch the eyes in the first corrected cut. "Looking at the lens" is learned from the take itself (where the eyes sit most of the time); if the eyes read a little low through the whole take, `--gaze-lift 0.03` raises the target. It moves the eyes up to about 20 degrees; a bigger look-away is treated as meant.
- **The quality check and the earshot sound wait on disk space.** `setup.sh` refuses any install that would leave under 25 GB free, and this Mac sat just under that on 2026-12-10. Both skip with one line until installed.
- **No motion graphics, B-roll or music** in the core. Those come from the tools below, by hand.
- **No posting or scheduling.** The kit writes the test sheet. You post.

## Use it

```bash
bash setup.sh --with transcribe --with gaze
```

```bash
python3 scripts/five_cuts.py --in my-take.mp4 --hooks examples/hooks.example.json --out out/day-1 --series "Day 1 of 180"
```

Add `--gaze` to pull glances back to the lens. For a horizontal video that does not go through the cutter (a VSL), run the step on its own:

```bash
.venv/bin/python scripts/gaze.py --in my-vsl.mov --out my-vsl-gaze.mp4
```

To use it from Claude Code, copy `skill/` to `~/.claude/skills/five-cuts/`, then paste a video and ask for an edit.

### From your own Claude Code (any Mac)

```bash
git clone https://github.com/Miguel-Thorpe/five-cuts.git ~/five-cuts && cd ~/five-cuts && bash setup.sh --with transcribe && mkdir -p ~/.claude/skills/five-cuts && cp -R skill/. ~/.claude/skills/five-cuts/
```

Then open Claude Code in `~/five-cuts`, point it at a video file and say "edit this with five-cuts." It needs ffmpeg (`brew install ffmpeg`), Python 3 and [uv](https://docs.astral.sh/uv/). Nothing leaves the Mac: the transcriber runs locally.

To check your install with a spoken test clip (macOS `say`):

```bash
bash examples/make_speech_clip.sh examples/speech-take.mp4 && python3 scripts/five_cuts.py --in examples/speech-take.mp4 --hooks examples/hooks.example.json --out out/test
```

## The tools it stands on

`upstream.lock.json` pins every outside tool to a full commit. `bash setup.sh --all` installs all eleven into `vendor/` (git-ignored) as sparse clones without their demo media; add `--deps` for each tool's own dependencies where it has a one-line install. Details are in `docs/UPSTREAMS-AND-LICENSES.md`.

| Tool | Status in five-cuts |
|---|---|
| win4r/video-director | Wired: the quality check on every cut |
| nateherkai/herk-edit-kit | Wired: its rules are in `docs/EDITING-RULES.md` and the caption style |
| Leonxlnx/earshot | Wired: `--sfx earshot` |
| heygen-com/hyperframes | By hand: motion-graphic cards, by hand |
| kurbaitaev/ghost-editor | By hand: best take of each line, by hand |
| openfilm/openfilm | By hand: timeline touch-ups and a music bed, by hand |
| OpenMontageInc/OpenMontage | By hand: reference reading |
| CristianOlivera1/openvid | By hand: product-demo inserts, by hand |
| shreyaskarnik/argo | By hand: site or app demo inserts, by hand |
| lemomo-ai/lemo-opuscar | Reference only |
| vincentsch/explainroo | Reference only |
