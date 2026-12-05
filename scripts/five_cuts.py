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


def has_audio(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
               "stream=index", "-of", "csv=p=0", str(path)])
    return bool(out.strip())


def keep_segments(path, noise_db, min_silence, pad):
    """Return the [start, end] spans that hold speech, with a little air kept."""
    total = duration(path)
    log = run(["ffmpeg", "-hide_banner", "-i", str(path), "-vn", "-af",
               f"silencedetect=noise={noise_db}dB:d={min_silence}", "-f", "null", "-"],
              capture=True)
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", log)]
    if len(ends) < len(starts):
        ends.append(total)
    keep, cursor = [], 0.0
    for s, e in zip(starts, ends):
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


def build_body(src, segments, dst):
    """Cut the silences, crop to 9:16, grade lightly and level the loudness."""
    parts, labels = [], ""
    for i, (s, e) in enumerate(segments):
        parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[a{i}]")
        labels += f"[v{i}][a{i}]"
    n = len(segments)
    parts.append(f"{labels}concat=n={n}:v=1:a=1[vc][ac]")
    parts.append(f"[vc]{frame_chain()}[v]")
    parts.append("[ac]loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(src), "-filter_complex", ";".join(parts),
         "-map", "[v]", "-map", "[a]", *ENCODE, "-crf", "14", str(dst)])


def normalize_clip(src, dst):
    """Bring a separately recorded hook take to the same frame and loudness."""
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(src), "-vf", frame_chain(),
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", *ENCODE, "-crf", "14", str(dst)])


def reorder(body, span, dst):
    """Play span [s, e] of the body first, then the body from the top."""
    s, e = span
    fc = (f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v0];"
          f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[a0];"
          f"[v0][a0][0:v][0:a]concat=n=2:v=1:a=1[v][a]")
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(body), "-filter_complex", fc,
         "-map", "[v]", "-map", "[a]", *ENCODE, "-crf", "14", str(dst)])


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


def finish(src, dst, tmp, tag, font, hook, hook_seconds, series, cta, srt):
    """Burn the hook, the series tag, the call to action and any captions."""
    total = duration(src)
    filters = []
    if srt:
        style = ("FontName=Arial,FontSize=13,Bold=1,PrimaryColour=&H00FFFFFF,"
                 "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=120")
        filters.append(f"subtitles='{esc(srt)}':force_style='{style}'")
    if hook:
        filters.append(text_box(tmp, f"hook_{tag}", hook, font, 68, SAFE_TOP + 40,
                                f"lt(t,{hook_seconds})", 22))
    if series:
        filters.append(text_box(tmp, f"series_{tag}", series, font, 38, SAFE_TOP - 70,
                                "gte(t,0)", 40))
    if cta:
        filters.append(text_box(tmp, f"cta_{tag}", cta, font, 56, SAFE_BOTTOM - 220,
                                f"gte(t,{max(0.0, total - 4.0):.2f})", 26))
    cmd = ["ffmpeg", "-hide_banner", "-y", "-i", str(src)]
    if filters:
        cmd += ["-vf", ",".join(filters)]
    cmd += [*ENCODE, "-crf", "18", "-c:a", "copy", str(dst)]
    run(cmd)
    return duration(dst)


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
    ap.add_argument("--min-silence", type=float, default=0.45, help="shorter pauses are kept")
    ap.add_argument("--pad", type=float, default=0.12, help="air kept around each phrase")
    ap.add_argument("--keep-silence", action="store_true", help="skip the silence cut")
    args = ap.parse_args()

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
        if args.keep_silence:
            total = duration(src)
            segments = [[0.0, total]]
        else:
            segments, total = keep_segments(src, args.noise_db, args.min_silence, args.pad)
        body = tmp / "body.mp4"
        build_body(src, segments, body)
        body_len = duration(body)
        print(f"raw {total:.1f}s -> body {body_len:.1f}s ({len(segments)} kept spans)")

        rows = []
        for i, v in enumerate(variants):
            tag = str(v.get("id") or "ABCDE"[i])
            base = body
            if v.get("cold_open"):
                s, e = map(float, v["cold_open"])
                if not 0 <= s < e <= body_len:
                    sys.exit(f"variant {tag}: cold_open must sit inside 0 to {body_len:.1f}s")
                base = tmp / f"reordered_{tag}.mp4"
                reorder(body, (s, e), base)
            if v.get("hook_clip"):
                clip = Path(v["hook_clip"]).expanduser()
                if not clip.exists():
                    sys.exit(f"variant {tag}: hook_clip not found: {clip}")
                norm, joined = tmp / f"hookclip_{tag}.mp4", tmp / f"joined_{tag}.mp4"
                normalize_clip(clip, norm)
                join(norm, base, joined)
                base = joined
            dst = out / f"{src.stem}-hook-{tag}.mp4"
            length = finish(base, dst, tmp, tag, font, v.get("hook", ""), args.hook_seconds,
                            args.series, v.get("cta", ""), args.srt)
            rows.append({"variant": tag, "file": dst.name, "seconds": round(length, 1),
                         "hook": v.get("hook", ""), "hook_type": v.get("hook_type", ""),
                         "cold_open": bool(v.get("cold_open")),
                         "recorded_hook": bool(v.get("hook_clip")), "cta": v.get("cta", "")})
            print(f"  {dst.name}  {length:.1f}s")

    (out / "manifest.json").write_text(json.dumps(
        {"source": src.name, "raw_seconds": round(total, 1), "body_seconds": round(body_len, 1),
         "kept_spans": len(segments), "series": args.series, "variants": rows}, indent=2),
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
