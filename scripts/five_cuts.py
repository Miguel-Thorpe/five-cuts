#!/usr/bin/env python3
"""five_cuts.py: one raw talking-head take in, five finished vertical cuts out.

Each cut shares the same body and carries a different hook, so the five files
are an A/B test of the hook. Needs only ffmpeg and ffprobe.

    python3 scripts/five_cuts.py --in raw.mp4 --hooks hooks.json --out out/

hooks.json is a list of 1 to 5 variants:
    [{"id": "A", "hook": "Text shown on screen for the first seconds",
      "hook_clip": "optional/path/to/a/recorded/hook/take.mp4",
      "cold_open": [12.4, 15.9],   # optional: seconds of the CUT body to play first
      "cta": "optional call to action text for the last seconds"}]
"""
import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

W, H, FPS = 1080, 1920, 30
ROOT = Path(__file__).resolve().parents[1]
# video-director's post-render check, installed by: bash setup.sh --with video-director --deps
QA_SCRIPT = ROOT / "vendor/video-director/video-director/scripts/qa_video.py"
# One soft sound where the picture jumps (cold open seam, hook clip seam), never on
# every cut and never a laser or zap (docs/EDITING-RULES.md, rules 41 and 42).
SFX_SOUND, SFX_DB = "slide/paper", -8
# Speech starts within 0.1 s of the first frame; the last word gets room to decay.
HEAD_PAD, TAIL_PAD = 0.08, 0.25
# Instagram, TikTok and Shorts cover the top and bottom of the frame with their
# own buttons and caption. Text stays between these two lines.
SAFE_TOP, SAFE_BOTTOM = int(H * 0.14), int(H * 0.65)
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def run(cmd, capture=False):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        sys.exit(f"FAILED: {' '.join(map(str, cmd[:6]))} ...\n{proc.stderr[-1500:]}")
    return proc.stderr if capture else proc.stdout


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


def picture_seconds(path, fallback):
    """Where the picture ends. A phone's sound often runs a few frames past it."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=duration", "-of", "default=nw=1:nk=1", str(path)])
    try:
        return min(fallback, float(out.strip()))
    except ValueError:
        return fallback


def has_audio(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
               "stream=index", "-of", "csv=p=0", str(path)])
    return bool(out.strip())


def silences(path, noise_db, min_silence, total):
    """The [start, end] stretches quieter than noise_db for at least min_silence seconds."""
    log = run(["ffmpeg", "-hide_banner", "-i", str(path), "-vn", "-af",
               f"silencedetect=noise={noise_db}dB:d={min_silence}", "-f", "null", "-"],
              capture=True)
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", log)]
    if len(ends) < len(starts):
        ends.append(total)
    return [[max(0.0, s), min(total, e)] for s, e in zip(starts, ends)]


def source_fps(path):
    """The take's frame rate, so every cut lands on a frame edge."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=avg_frame_rate,r_frame_rate", "-of", "default=nw=1:nk=1", str(path)])
    for rate in out.split():
        num, _, den = rate.partition("/")
        try:
            fps = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            continue
        if 1 <= fps <= 240:
            return fps
    return float(FPS)


def snap_to_frames(spans, fps, total):
    """Round every cut to the source frame grid. Video trims whole frames and audio trims
    samples; off-grid cuts leave each piece's picture and sound a fraction of a frame apart,
    and that drift adds up across a take with many cuts."""
    step = 1.0 / fps
    snapped = [[round(s / step) * step, min(total, round(e / step) * step)] for s, e in spans]
    return merge_spans(snapped) or [[0.0, total]]


def keep_segments(path, noise_db, min_silence, pad):
    """Return the [start, end] spans that hold speech, with a little air kept."""
    total = duration(path)
    keep, cursor = [], 0.0
    for s, e in silences(path, noise_db, min_silence, total):
        s, e = max(0.0, s), min(total, e)
        if s - cursor > 0.05:
            keep.append([max(0.0, cursor - pad), min(total, s + pad)])
        cursor = e
    if total - cursor > 0.05:
        keep.append([max(0.0, cursor - pad), total])
    merged = []
    for seg in keep:
        if merged and seg[0] <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], seg[1])
        else:
            merged.append(seg)
    return merged or [[0.0, total]], total


def frame_chain(grade=True):
    chain = (f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,"
             f"crop={W}:{H},setsar=1")
    if grade:
        chain += ",eq=contrast=1.06:saturation=1.12"
    return chain + ",format=yuv420p"


ENCODE = ["-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
          "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart"]


DECLICK = 0.004


def trim_pair(s, e, fps, i, fade_in=False, fade_out=False):
    """Filters that cut [s, e] out of input 0, for cuts already on the frame grid.
    The picture is cut halfway between frames, so no rounding can take in a frame on
    either side: the piece holds exactly round((e - s) * fps) frames. The sound is cut
    at the same frame edges, to the microsecond, so the two stay the same length.
    A splice inside the take gets a 4 ms ramp so it cannot click; too short to hear
    as a fade, and never used on the opening or on the last word (rules 8, 9, 23)."""
    half = 0.5 / fps
    audio = f"[0:a]atrim=start={s:.6f}:end={e:.6f},asetpts=PTS-STARTPTS"
    if fade_in:
        audio += f",afade=t=in:st=0:d={DECLICK}"
    if fade_out:
        audio += f",afade=t=out:st={max(0.0, e - s - DECLICK):.6f}:d={DECLICK}"
    return (f"[0:v]trim=start={max(0.0, s - half):.6f}:end={e - half:.6f},"
            f"setpts=PTS-STARTPTS[v{i}]", audio + f"[a{i}]")


def build_body(src, segments, dst, fps=FPS):
    """Cut the silences, crop to 9:16, grade lightly and level the loudness."""
    parts, labels, n = [], "", len(segments)
    for i, (s, e) in enumerate(segments):
        parts.extend(trim_pair(s, e, fps, i, fade_in=i > 0, fade_out=i < n - 1))
        labels += f"[v{i}][a{i}]"
    parts.append(f"{labels}concat=n={n}:v=1:a=1[vc][ac]")
    parts.append(f"[vc]{frame_chain()}[v]")
    # -2 dBTP here leaves room for the AAC encode, so the finished file measures at
    # or under -1.5 dBTP (docs/EDITING-RULES.md, rule 44).
    parts.append("[ac]loudnorm=I=-14:TP=-2:LRA=11[a]")
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(src), "-filter_complex", ";".join(parts),
         "-map", "[v]", "-map", "[a]", *ENCODE, "-crf", "14", str(dst)])


def normalize_clip(src, dst):
    """Bring a separately recorded hook take to the same frame and loudness."""
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(src), "-vf", frame_chain(),
         "-af", "loudnorm=I=-14:TP=-2:LRA=11", *ENCODE, "-crf", "14", str(dst)])


def gaze_ready(python):
    """The gaze step runs on a Mac: Apple's Vision finds the eyes, numpy moves them."""
    return (sys.platform == "darwin" and bool(shutil.which("xcrun")) and python.exists()
            and subprocess.run([str(python), "-c", "import numpy"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL).returncode == 0)


def fix_gaze(python, src, dst, lift=0.0):
    """Keep the eyes on the lens (scripts/gaze.py). Picture only: the sound is copied
    as is and every frame keeps its time, so cuts and captions still line up."""
    proc = subprocess.run([str(python), str(Path(__file__).with_name("gaze.py")),
                           "--in", str(src), "--out", str(dst), "--lift", str(lift)],
                          capture_output=True, text=True)
    if proc.returncode:
        sys.exit(f"gaze failed: {proc.stderr.strip()[-600:]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def reorder(body, span, dst):
    """Play span [s, e] of the body first, then the body from the top.
    The span must already sit on the body's frame grid (FPS). It is cut to its own file
    first: one graph reading the body twice would hold every frame before the span in
    memory, about 93 MB a second of body."""
    s, e = span
    # Uncompressed sound keeps the piece exactly e - s long; AAC would pad it and push
    # the body, and every caption after the seam, a frame late.
    piece = dst.with_name(dst.stem + "_cold.mov")
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(body), "-filter_complex",
         ";".join(trim_pair(s, e, FPS, 0, fade_out=True)), "-map", "[v0]", "-map", "[a0]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "14", "-pix_fmt", "yuv420p",
         "-c:a", "pcm_s16le", "-ar", "48000", str(piece)])
    join(piece, body, dst)


def join(first, second, dst):
    fc = "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]"
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(first), "-i", str(second),
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]", *ENCODE, "-crf", "14", str(dst)])


def esc(path):
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def text_box(tmp, name, text, font, size, y, enable, wrap):
    """A drawtext filter that reads its words from a file, so no escaping bugs."""
    f = Path(tmp) / f"{name}.txt"
    f.write_text("\n".join(textwrap.wrap(text.strip(), wrap)), encoding="utf-8")
    return (f"drawtext=fontfile='{esc(font)}':textfile='{esc(f)}':fontsize={size}:"
            f"fontcolor=white:line_spacing=14:box=1:boxcolor=black@0.62:boxborderw=26:"
            f"x=(w-text_w)/2:y={y}:enable='{enable}'")


def finish(src, dst, tmp, tag, font, hook, hook_seconds, series, cta, srt, sfx=None, seams=()):
    """Burn the hook, the series tag, the call to action and any captions."""
    total = duration(src)
    filters = []
    if srt:
        # srt is an .ass file written by write_ass, in true 1080x1920 pixel units.
        filters.append(f"subtitles='{esc(srt)}'")
    if hook:
        filters.append(text_box(tmp, f"hook_{tag}", hook, font, 68, SAFE_TOP + 40,
                                f"lt(t,{hook_seconds})", 22))
    if series:
        filters.append(text_box(tmp, f"series_{tag}", series, font, 38, SAFE_TOP - 70,
                                "gte(t,0)", 40))
    if cta:
        # 22 characters a line keeps the box clear of the right-side buttons.
        cta_lines = max(1, len(textwrap.wrap(cta.strip(), 22)))
        filters.append(text_box(tmp, f"cta_{tag}", cta, font, 56,
                                SAFE_BOTTOM - 220 - 70 * (cta_lines - 1),
                                f"gte(t,{max(0.0, total - 4.0):.2f})", 22))
    cmd = ["ffmpeg", "-hide_banner", "-y", "-i", str(src)]
    seams = [t for t in seams if 0 < t < total]
    if sfx and seams:
        n = len(seams)
        graph = [f"[0:v]{','.join(filters) or 'null'}[v]",
                 f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={SFX_DB}dB,"
                 f"asplit={n}" + "".join(f"[s{i}]" for i in range(n))]
        graph += [f"[s{i}]adelay={int(max(0.0, t - 0.1) * 1000)}:all=1[d{i}]"
                  for i, t in enumerate(seams)]
        # The sound adds energy, so the finished mix is leveled again to -14 LUFS and
        # -2 dBTP (rules 19 and 44), not only the voice before it.
        graph.append("[0:a]" + "".join(f"[d{i}]" for i in range(n)) +
                     f"amix=inputs={n + 1}:duration=first:normalize=0,"
                     "loudnorm=I=-14:TP=-2:LRA=11,aresample=48000[a]")
        cmd += ["-i", str(sfx), "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
                *ENCODE, "-crf", "18", str(dst)]
    else:
        if filters:
            cmd += ["-vf", ",".join(filters)]
        cmd += [*ENCODE, "-crf", "18", "-c:a", "copy", str(dst)]
    run(cmd)
    return duration(dst)


def make_sfx(spec, tmp):
    """The seam sound: a file you pass, or one earshot renders; None when there is none."""
    if not spec:
        return None
    if spec != "earshot":
        path = Path(spec).expanduser()
        if not path.exists():
            sys.exit(f"--sfx file not found: {path}")
        return path
    exe = shutil.which("earshot")
    if not exe:
        print("sound skipped: earshot is not installed (bash setup.sh --with earshot --deps)")
        return None
    wav = Path(tmp) / "seam.wav"
    proc = subprocess.run([exe, "make", SFX_SOUND, "-o", str(wav)], capture_output=True, text=True)
    if proc.returncode or not wav.exists():
        print(f"sound skipped: earshot failed: {proc.stderr.strip()[-300:]}")
        return None
    return wav


def qa_ready(python):
    return QA_SCRIPT.exists() and python.exists() and not subprocess.run(
        [str(python), "-c", "import numpy, PIL"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def run_qa(python, video, folder):
    """Measure a finished cut with video-director's qa_video.py; PASS, WARN, FAIL or ERROR."""
    report = folder / "report.json"
    report.unlink(missing_ok=True)
    proc = subprocess.run([str(python), str(QA_SCRIPT), str(video), "--out", str(folder),
                           "--lufs", "-14", "--tp", "-1.5"], capture_output=True, text=True)
    # qa_video.py exits 0 (PASS or WARN), 1 (FAIL) or 2 (could not run); anything else,
    # such as a killed process, is an error, and only a report written by this run counts.
    if proc.returncode not in (0, 1) or not report.exists():
        return {"level": "ERROR", "fails": [proc.stderr.strip()[-300:]]}
    checks = json.loads(report.read_text(encoding="utf-8"))["checks"]
    levels = {c["level"] for c in checks}
    return {"level": "FAIL" if "FAIL" in levels else "WARN" if "WARN" in levels else "PASS",
            "report": str(folder / "report.md"),
            "fails": [f"{c['check']}: {c['detail']}" for c in checks if c["level"] == "FAIL"]}


def cta_said(words, cta, body_len, window=15.0):
    """True when most of the on-screen call to action is spoken near the end of the take."""
    terms = [match_word(t) for t in cta.split() if len(clean_word(t)) > 2]
    if not terms or not words:
        return None
    tail = {match_word(w["w"]) for w in words if w["end"] >= body_len - window}
    return sum(t in tail for t in terms) / len(terms) >= 0.6


FILLER = re.compile(r'(u+h*m+|u+h+|e+r+m*|a+h+|h+m+|m{2,})')


FILLER_GAP = 0.08  # a filler is cut only with at least this much quiet on both sides


def is_filler(value):
    return bool(FILLER.fullmatch(clean_word(value)))


def loose_fillers(words):
    """Fillers with a pause on both sides. Nate's rule: one that runs straight into the next
    word stays, because cutting it clips the words around it (EDITING-PLAYBOOK.md line 48)."""
    loose = []
    for k, w in enumerate(words):
        if not is_filler(w['w']):
            continue
        before = w['start'] - words[k-1]['end'] if k else 1.0
        after = words[k+1]['start'] - w['end'] if k + 1 < len(words) else 1.0
        if before >= FILLER_GAP and after >= FILLER_GAP:
            loose.append(w)
    return loose


_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
          "fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBER_WORDS = {w: str(i) for i, w in enumerate(_UNITS)}
for _i, _t in enumerate(_TENS):
    NUMBER_WORDS[_t] = str(20 + 10*_i)
    for _j in range(1, 10):
        NUMBER_WORDS[_t + _UNITS[_j]] = str(20 + 10*_i + _j)


def clean_word(value):
    return re.sub(r'[^a-z0-9]', '', value.lower())


def match_word(value):
    # Whisper writes "30" where a hook file may say "thirty"; compare them as equal.
    word = clean_word(value)
    return NUMBER_WORDS.get(word, word)


def merge_spans(spans):
    merged = []
    for s, e in sorted(spans):
        if e <= s:
            continue
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(e, merged[-1][1])
        else:
            merged.append([s, e])
    return merged


def keep_from_words(words, total, min_silence, pad):
    loose = loose_fillers(words)
    spoken = [w for w in words if not any(w is f for f in loose)]
    if not spoken:
        return [[0, total]]
    spans = []
    start = spoken[0]['start']
    end = spoken[0]['end']
    for w in spoken[1:]:
        gap = w['start'] - end
        filler_between = any(end <= f['start'] and f['end'] <= w['start'] for f in loose)
        if gap > min_silence or filler_between:
            spans.append([max(0, start-pad), min(total, end+pad)])
            start = w['start']
        end = w['end']
    spans.append([max(0, start-pad), min(total, end+pad)])
    spans[0][0] = max(0, spoken[0]['start'] - HEAD_PAD)
    spans[-1][1] = min(total, spoken[-1]['end'] + TAIL_PAD)
    kept = merge_spans(spans)
    for filler in loose:
        kept = merge_spans(piece for s, e in kept for piece in
                           ((s, min(e, filler['start'])), (max(s, filler['end']), e)))
    return kept


def cut_holes(spans, holes, pad, total=None):
    """Remove each hole from the kept spans, keeping pad seconds of air at both edges.
    Whisper can stretch a word over the pause after it; the audio shows the pause.
    A hole at the very start or end of the take keeps air only on its speech side:
    HEAD_PAD before the first sound, TAIL_PAD after the last, and no sliver beyond."""
    for s, e in holes:
        at_start, at_end = s <= 0.01, total is not None and e >= total - 0.01
        s = 0.0 if at_start else s + (TAIL_PAD if at_end else pad)
        e = total if at_end else e - (HEAD_PAD if at_start else pad)
        if e - s <= 0.05:
            continue
        spans = merge_spans(piece for a, b in spans for piece in
                            ((a, min(b, s)), (max(a, e), b)))
    return [span for span in spans if span[1] - span[0] > 0.05]


def fit_words_to_sound(words, quiet):
    """Whisper can stretch a word across the pause beside it. These times place words
    (captions, cold opens); cuts never use them, so fitting can never delete sound.
    A word with sound on one side of a pause is trimmed to that sound. A word a pause
    splits into two sounds is ambiguous: the audio cannot say which sound is the word,
    so it keeps its full extent, its caption spans both, and it never starts or ends
    a named cold open."""
    fitted = []
    for w in words:
        parts = [(w['start'], w['end'])]
        for qs, qe in quiet:
            parts = [p for a, b in parts for p in ((a, min(b, qs)), (max(a, qe), b))
                     if p[1] - p[0] >= 0.05]
        if len(parts) == 1 and parts[0] != (w['start'], w['end']):
            fitted.append({**w, 'start': parts[0][0], 'end': parts[0][1]})
        elif len(parts) > 1:
            fitted.append({**w, 'start': parts[0][0], 'end': parts[-1][1], 'ambiguous': True})
        else:
            fitted.append(w)
    return fitted


def remap_words(words, spans):
    """Place each word on the cut timeline, from where its kept sound starts to where it
    ends. A word the cut clips keeps the part that survives; a word split across a cut
    spans its kept pieces, which now sit side by side. Each word appears once."""
    offsets, acc = [], 0.0
    for s, e in spans:
        offsets.append(acc)
        acc += e - s
    result = []
    for w in words:
        end = max(w['end'], w['start'] + 0.01)
        hit = [k for k, (s, e) in enumerate(spans) if min(e, end) > max(s, w['start'])]
        if not hit:
            continue
        a, b = hit[0], hit[-1]
        result.append({**w, 'start': max(spans[a][0], w['start']) - spans[a][0] + offsets[a],
                       'end': min(spans[b][1], end) - spans[b][0] + offsets[b]})
    return result


def words_between(words, s, e):
    """The words inside [s, e] of the body, re-timed to start at zero (cold-open captions)."""
    return [{**w, 'start': max(s, w['start']) - s, 'end': min(e, w['end']) - s}
            for w in words if w['start'] >= s - 0.02 and w['end'] <= e + 0.02]


def remap_cues(cues, spans):
    result = []
    offset = 0
    for s, e in spans:
        for cue in cues:
            left, right = max(s, cue['start']), min(e, cue['end'])
            if right > left:
                result.append({'start': left-s+offset, 'end': right-s+offset,
                               'text': cue['text']})
        offset += e-s
    return result


def caption_cues(words):
    cues, group = [], []
    for w in (w for w in words if not is_filler(w['w'])):
        if group and (len(group) == 3 or w['end']-group[0]['start'] > 1.6 or
                      w['start']-group[-1]['end'] > .35 or
                      group[-1]['w'].strip().endswith(('.', '?', '!', ',', ';', ':'))):
            cues.append({'start': group[0]['start'], 'end': group[-1]['end'],
                         'text': ' '.join(x['w'].strip() for x in group).rstrip('.,;:')})
            group = []
        group.append(w)
    if group:
        cues.append({'start': group[0]['start'], 'end': group[-1]['end'],
                     'text': ' '.join(x['w'].strip() for x in group).rstrip('.,;:')})
    return cues


def shift_cues(cues, seconds):
    return [{**c, 'start': c['start']+seconds, 'end': c['end']+seconds} for c in cues]


def parse_srt(data):
    def seconds(stamp):
        h, m, rest = stamp.replace(',', '.').split(':')
        return int(h)*3600 + int(m)*60 + float(rest)
    cues = []
    for block in re.split(r'\n\s*\n', data.strip()):
        lines = block.splitlines()
        timing = next((i for i, line in enumerate(lines) if ' --> ' in line), None)
        if timing is None:
            continue
        s, e = lines[timing].split(' --> ', 1)
        cues.append({'start': seconds(s), 'end': seconds(e),
                     'text': ' '.join(lines[timing+1:])})
    return cues


def write_srt(cues, path):
    def stamp(t):
        ms = round(max(0, t)*1000)
        h, rem = divmod(ms, 3600000)
        m, rem = divmod(rem, 60000)
        s, rem = divmod(rem, 1000)
        return f'{h:02}:{m:02}:{s:02},{rem:03}'
    path.write_text(''.join(f"{i}\n{stamp(c['start'])} --> {stamp(c['end'])}\n{c['text']}\n\n"
                            for i, c in enumerate(cues, 1)), encoding='utf-8')


CAPTION_BOTTOM = int(H * 0.645)  # caption box sits just inside the 65 percent safe line
CAPTION_BORDER = 16  # the dark box reaches this far past the text on every side


def fill_gaps(cues, max_gap=0.35):
    """Hard swap: hold each caption until the next one when the gap is short, so captions never blink."""
    out = [dict(c) for c in cues]
    for a, b in zip(out, out[1:]):
        if 0 <= b['start'] - a['end'] < max_gap:
            a['end'] = b['start']
    return out


def write_ass(cues, path, bottom=CAPTION_BOTTOM):
    """Captions as ASS in 1080x1920 pixels: white bold text in one dark box (Nate's rule)."""
    def stamp(t):
        cs = round(max(0, t) * 100)
        h, rem = divmod(cs, 360000)
        m, rem = divmod(rem, 6000)
        sec, cs = divmod(rem, 100)
        return f"{h}:{m:02}:{sec:02}.{cs:02}"
    def clean(text):
        return re.sub(r'[{}\\]', '', text).replace('\n', ' ').strip()
    head = ("[Script Info]\nScriptType: v4.00+\n"
            f"PlayResX: {W}\nPlayResY: {H}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, "
            "Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Cap,Arial,64,&H00FFFFFF,&H00FFFFFF,&H1E0E0E0E,&H00000000,-1,0,0,0,100,100,0,0,"
            f"3,{CAPTION_BORDER},0,2,80,80,{H - int(bottom) + CAPTION_BORDER},1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    lines = [f"Dialogue: 0,{stamp(c['start'])},{stamp(c['end'])},Cap,,0,0,0,,{clean(c['text'])}"
             for c in fill_gaps(cues) if c['end'] > c['start'] and clean(c['text'])]
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def find_cold_open_text(words, phrase):
    target = [match_word(w) for w in phrase.split() if clean_word(w)]
    terms = [match_word(w['w']) for w in words]
    unsure = None
    for i in range(len(terms)-len(target)+1):
        if terms[i:i+len(target)] == target:
            first, last = words[i], words[i+len(target)-1]
            if first.get('ambiguous') or last.get('ambiguous'):
                unsure = first if first.get('ambiguous') else last
                continue
            return (round(max(0, first['start']-.05), 3), round(last['end']+.12, 3))
    if unsure:
        raise ValueError(f"cold_open_text {phrase!r}: the timing of {unsure['w'].strip()!r} "
                         "spans a pause, so where it starts or ends is a guess; name a phrase "
                         "that starts and ends on other words, or give cold_open as [start, end]")
    raise ValueError(f'cold_open_text not found: {phrase}')


def auto_cold_open(words, total):
    # Pick whole sentences, 2.5 to 7 seconds long, after 15 percent of the body.
    # Prefer a run with a number in it or a question, then the earliest run.
    def ends(w):
        return w['w'].strip().endswith(('.', '?', '!'))
    candidates = []
    for i, first in enumerate(words):
        if first['start'] < total*.15 or (i and not ends(words[i-1])) or first.get('ambiguous'):
            continue
        for j in range(i, len(words)):
            last = words[j]
            length = last['end'] - first['start']
            if length > 7:
                break
            if length >= 2.5 and (ends(last) or j == len(words) - 1):
                if last.get('ambiguous'):
                    break
                run = words[i:j+1]
                score = 2*any(any(c.isdigit() for c in w['w']) for w in run) + int(last['w'].strip().endswith('?'))
                candidates.append((-score, first['start'], last['end']))
                break
    if not candidates:
        raise ValueError('no 2.5 to 7 second run of whole sentences to use as a cold open; '
                         'name one with cold_open_text')
    _, s, e = min(candidates)
    return round(max(0, s-.05), 3), round(min(total, e+.12), 3)

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--in", dest="src", required=True, help="raw take (any format ffmpeg reads)")
    ap.add_argument("--hooks", required=True, help="hooks.json, 1 to 5 variants")
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--series", default="", help='small tag kept on screen, e.g. "Day 1 of 180"')
    ap.add_argument("--srt", default="", help="captions file to burn in (optional)")
    ap.add_argument("--font", default="", help="bold .ttf to use for on-screen text")
    ap.add_argument("--hook-seconds", type=float, default=3.5)
    ap.add_argument("--noise-db", type=float, default=-32.0, help="quieter than this is silence")
    ap.add_argument("--min-silence", type=float,
                    help="shorter pauses are kept (default 0.3 s by words, 0.45 s by silence)")
    ap.add_argument("--pad", type=float,
                    help="air kept around each phrase (default 0.1 s by words, 0.12 s by silence)")
    ap.add_argument("--keep-silence", action="store_true", help="skip the silence cut")
    ap.add_argument("--no-transcribe", action="store_true")
    ap.add_argument("--require-transcript", action="store_true")
    ap.add_argument("--model", choices=("small.en", "base.en", "medium.en"), default="small.en")
    ap.add_argument("--vocab", default=str(Path(__file__).resolve().parents[1] / "examples" / "vocab.txt"))
    ap.add_argument("--cut-mode", choices=("words", "silence"))
    ap.add_argument("--caption-y", type=float, default=0.645,
                    help="bottom edge of the caption box, as a share of the height (0.45 to 0.65); "
                         "raise it if captions cover the mouth or chin")
    ap.add_argument("--sfx", default="",
                    help='one soft sound where the picture jumps: "earshot" or a .wav path')
    ap.add_argument("--no-qa", action="store_true", help="skip the video-director check")
    ap.add_argument("--gaze", action="store_true",
                    help="pull small glances back to the lens (Mac only, free, on the machine)")
    ap.add_argument("--gaze-lift", type=float, default=0.0,
                    help="raise the gaze target this many eye widths (prompter under the lens)")
    args = ap.parse_args()
    if not 0.45 <= args.caption_y <= 0.65:
        sys.exit("--caption-y must sit between 0.45 and 0.65, inside the safe zone")

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is not installed. Run: bash setup.sh")
    src = Path(args.src).expanduser().resolve()
    if not src.exists():
        sys.exit(f"No such file: {src}")
    if not has_audio(src):
        sys.exit("The take has no audio track. five_cuts needs speech to find the cuts.")
    variants = json.loads(Path(args.hooks).read_text(encoding="utf-8"))
    if not 1 <= len(variants) <= 5:
        sys.exit("hooks.json must hold 1 to 5 variants.")
    font = args.font or next((f for f in FONT_CANDIDATES if Path(f).exists()), "")
    if not font:
        sys.exit("No bold font found. Pass one with --font /path/to/font.ttf")
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="fivecuts_") as tmp:
        tmp = Path(tmp)
        transcript = None
        python = ROOT / ".venv/bin/python"
        if args.gaze and not gaze_ready(python):
            sys.exit("--gaze needs a Mac with the Xcode command line tools and numpy in .venv: "
                     "bash setup.sh --with gaze")
        if not args.srt and not args.no_transcribe:
            if not python.exists() or subprocess.run(
                    [str(python), "-c", "import faster_whisper"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                print("no transcriber: run bash setup.sh --with transcribe")
            else:
                raw_json = out / "words.json"
                command = [str(python), str(Path(__file__).with_name("transcribe.py")),
                           str(src), "--out", str(raw_json), "--model", args.model,
                           "--vocab", args.vocab]
                proc = subprocess.run(command, capture_output=True, text=True)
                if proc.returncode:
                    if args.require_transcript:
                        sys.exit(f"transcriber failed: {proc.stderr.strip()[-600:]}")
                    print(f"transcriber failed, cutting on silence instead: "
                          f"{proc.stderr.strip()[-300:]}")
                else:
                    print(proc.stdout.strip())
                    transcript = json.loads(raw_json.read_text(encoding="utf-8"))
                    (out / "transcript.txt").write_text(
                        "\n".join(s["text"].strip() for s in transcript["segments"]) + "\n",
                        encoding="utf-8")
        if args.require_transcript and not (transcript or args.srt):
            sys.exit("transcript required: run bash setup.sh --with transcribe")
        cut_mode = args.cut_mode or ("words" if transcript else "silence")
        if cut_mode == "words" and not transcript:
            sys.exit("words cut mode requires automatic transcription")
        by_words = cut_mode == "words"
        if args.min_silence is None:
            args.min_silence = 0.3 if by_words else 0.45
        if args.pad is None:
            args.pad = 0.1 if by_words else 0.12
        total = duration(src)
        holes, placed = [], transcript["words"] if transcript else []
        if transcript and not args.keep_silence:
            # The pauses the audio shows. Cuts use Whisper's own word times plus these
            # holes; captions and cold opens use the words fitted to the sound.
            holes = silences(src, args.noise_db, max(args.min_silence, 0.45), total)
            placed = fit_words_to_sound(transcript["words"], holes)
        if args.keep_silence:
            segments = [[0.0, total]]
        elif cut_mode == "words":
            segments = keep_from_words(transcript["words"], total, args.min_silence, args.pad)
            segments = cut_holes(segments, holes, args.pad, total) or segments
        else:
            segments, total = keep_segments(src, args.noise_db, args.min_silence, args.pad)
        fps = source_fps(src)
        # The last cut ends where the picture does, so the sound never outlasts it.
        segments = snap_to_frames(segments, fps, picture_seconds(src, total))
        body_words = remap_words(placed, segments) if transcript else []
        body_cues = (remap_cues(parse_srt(Path(args.srt).read_text(encoding="utf-8")), segments)
                     if args.srt else caption_cues(body_words))
        body = tmp / "body.mp4"
        build_body(src, segments, body, fps)
        gaze = None
        if args.gaze:
            fixed = tmp / "body_gaze.mp4"
            gaze = fix_gaze(python, body, fixed, args.gaze_lift)
            body = fixed
            print(f"gaze: {gaze['moved']} of {gaze['frames']} frames pulled back to the lens")
        body_len = duration(body)
        print(f"raw {total:.1f}s -> body {body_len:.1f}s ({len(segments)} kept spans)")

        sfx = make_sfx(args.sfx, tmp)
        qa = not args.no_qa and qa_ready(python)
        if not args.no_qa and not qa:
            print("quality check skipped: bash setup.sh --with video-director --deps")
        rows = []
        colds = []
        for i, v in enumerate(variants):
            for key in ("id", "hook", "hook_type", "cta", "cold_open_text", "hook_clip"):
                v[key] = v.get(key) or ""
            if v["hook_clip"]:
                clip = Path(v["hook_clip"]).expanduser()
                if not clip.exists():
                    sys.exit(f"variant {v['id'] or 'ABCDE'[i]}: hook_clip not found: {clip}")
                if not has_audio(clip):
                    sys.exit(f"variant {v['id'] or 'ABCDE'[i]}: hook_clip has no audio track")
            cold = v.get("cold_open")
            try:
                if v.get("cold_open_text"):
                    if not body_words:
                        raise ValueError("cold_open_text needs automatic transcription")
                    cold = find_cold_open_text(body_words, v["cold_open_text"])
                elif cold == "auto":
                    if not body_words:
                        raise ValueError('cold_open "auto" needs automatic transcription')
                    cold = auto_cold_open(body_words, body_len)
            except ValueError as err:
                sys.exit(f"variant {v['id'] or 'ABCDE'[i]}: {err}")
            if cold:
                # The body is FPS frames a second; the cold open is cut on that grid.
                s, e = (round(float(t) * FPS) / FPS for t in cold)
                cold = (s, min(e, body_len))
                if not 0 <= s < cold[1] <= body_len:
                    sys.exit(f"variant {v['id'] or 'ABCDE'[i]}: cold_open must sit inside "
                             f"0 to {body_len:.1f}s")
            colds.append(cold)
        for i, v in enumerate(variants):
            tag = str(v["id"] or "ABCDE"[i])
            base = body
            cold = colds[i]
            cues = list(body_cues)
            seams = []
            if cold:
                s, e = cold
                base = tmp / f"reordered_{tag}.mp4"
                reorder(body, (s, e), base)
                # Captions for the cold open come from its own words, so the words on
                # either side of it never show; a supplied .srt is clipped instead.
                preview = (remap_cues(body_cues, [[s, e]]) if args.srt else
                           caption_cues(words_between(body_words, s, e)))
                cues = preview + shift_cues(body_cues, e-s)
                seams.append(e - s)
            if v["hook_clip"]:
                clip = Path(v["hook_clip"]).expanduser()
                norm, joined = tmp / f"hookclip_{tag}.mp4", tmp / f"joined_{tag}.mp4"
                normalize_clip(clip, norm)
                if args.gaze:
                    fixed = tmp / f"hookclip_{tag}_gaze.mp4"
                    fix_gaze(python, norm, fixed, args.gaze_lift)
                    norm = fixed
                join(norm, base, joined)
                base = joined
                clip_seconds = duration(norm)
                cues = shift_cues(cues, clip_seconds)
                seams = [clip_seconds] + [t + clip_seconds for t in seams]
                if transcript:
                    hook_json = tmp / f"hook_{tag}.json"
                    proc = subprocess.run([str(python), str(Path(__file__).with_name("transcribe.py")),
                                           str(clip), "--out", str(hook_json), "--model", args.model,
                                           "--vocab", args.vocab], capture_output=True, text=True)
                    if proc.returncode:
                        print(f"    note: no captions on the recorded hook, the transcriber "
                              f"failed: {proc.stderr.strip()[-200:]}")
                    else:
                        cues = caption_cues(json.loads(hook_json.read_text())["words"]) + cues
            dst = out / f"{src.stem}-hook-{tag}.mp4"
            srt_path = out / f"{src.stem}-hook-{tag}.srt"
            write_srt(fill_gaps(cues), srt_path)
            ass_path = tmp / f"captions_{tag}.ass"
            write_ass(cues, ass_path, H * args.caption_y)
            length = finish(base, dst, tmp, tag, font, v["hook"], args.hook_seconds,
                            args.series, v["cta"], ass_path if cues else None, sfx, seams)
            check = run_qa(python, dst, out / "qa" / tag) if qa else None
            said = cta_said(body_words, v["cta"], body_len)
            rows.append({"variant": tag, "file": dst.name, "seconds": round(length, 1),
                         "hook": v["hook"], "hook_type": v["hook_type"],
                         "cold_open": bool(cold), "cold_open_span": list(cold) if cold else None,
                         "recorded_hook": bool(v["hook_clip"]), "cta": v["cta"],
                         "cta_said": said, "sound_at": [round(t, 2) for t in seams] if sfx else [],
                         "qa": check})
            print(f"  {dst.name}  {length:.1f}s" + (f"  QA {check['level']}" if check else ""))
            for line in (check or {}).get("fails", []):
                print(f"    FAIL {line}")
            if said is False:
                print(f"    note: the call to action on screen is not something you say at the end")

    (out / "manifest.json").write_text(json.dumps(
        {"source": src.name, "raw_seconds": round(total, 1), "body_seconds": round(body_len, 1),
         "kept_spans": len(segments), "series": args.series, "cut_mode": cut_mode,
         "gaze": gaze,
         "transcript": {"engine": transcript["engine"], "model": transcript["model"],
                        "word_count": len(transcript["words"]),
                        "seconds_taken": transcript["seconds_taken"]} if transcript else None,
         "variants": rows}, indent=2),
        encoding="utf-8")
    # One row per cut. Post one a day at the same hour, then fill in the numbers
    # from the platform after 48 hours and keep the hook type that held viewers.
    with open(out / "ab-test.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["variant", "file", "hook", "hook_type", "post_date", "post_time", "platform",
                    "views_48h", "hold_3s_pct", "avg_watch_seconds", "shares", "follows"])
        for r in rows:
            w.writerow([r["variant"], r["file"], r["hook"], r["hook_type"], "", "", "", "", "", "",
                        "", ""])
    print(f"done: {len(rows)} cuts, manifest.json and ab-test.csv in {out}")


if __name__ == "__main__":
    main()
