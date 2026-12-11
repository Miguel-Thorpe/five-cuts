#!/usr/bin/env python3
"""gaze.py: keep the speaker's eyes on the lens.

Free and on the Mac. Apple's Vision framework finds both eyes in every frame
(scripts/gaze_landmarks.swift, compiled on first use with the Xcode tools), and numpy
moves each iris back to where it sits when the speaker looks at the camera. Small
glances (at notes, the prompter, a second screen) are pulled back. Big deliberate
look-aways and blinks are left alone, and so is the natural flicker of the eyes.
Only the picture changes: the sound is copied as is, and every frame keeps its time.

    .venv/bin/python scripts/gaze.py --in take.mp4 --out take-gaze.mp4

"Looking at the camera" is learned from the take itself: the middle of where the eyes
sit across the whole take. A take where the speaker looks at the lens most of the time
gives the right answer with no setup. When the prompter sits under the lens and the eyes
read a little low the whole take, --lift raises the target (in eye widths, try 0.03).
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SWIFT = ROOT / "scripts" / "gaze_landmarks.swift"
HELPER = ROOT / "build" / "gaze_landmarks"

# Gaze is measured in eye widths: how far the pupil sits from the middle of the eye,
# along the line between the corners (x) and across it (y, down is positive).
DEADZONE = 0.03   # smaller moves are the eyes being alive; never touched
MAX_FIX = 0.15    # moves up to this size are pulled back in full (about 20 degrees)
FADE_END = 0.25   # past this the look-away is meant; the pull fades to nothing here
BLINK = 0.6       # an eye open less than this share of its usual height is blinking
# With the head turned, eyes that stay on the lens sit off center in the eye; that is
# not a glance. The pull fades out as the head leaves its usual pose (nose against the
# eyes, in eye-to-eye distances: 0.05 is about 9 degrees, 0.10 about 18).
HEAD_FULL, HEAD_NONE = 0.05, 0.10
BRIDGE = 6        # a blink this many frames long or shorter carries the pull across it
MAX_FOLD = 0.7    # the warp never moves a pixel past its neighbor (folding)


def run(cmd):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        sys.exit(f"FAILED: {' '.join(map(str, cmd[:6]))} ...\n{proc.stderr[-1500:]}")
    return proc.stdout


def helper():
    """The Vision helper, compiled once and again whenever its source changes."""
    if HELPER.exists() and HELPER.stat().st_mtime >= SWIFT.stat().st_mtime:
        return HELPER
    if not shutil.which("xcrun"):
        sys.exit("gaze needs the Xcode command line tools: xcode-select --install")
    HELPER.parent.mkdir(exist_ok=True)
    run(["xcrun", "swiftc", "-O", "-o", str(HELPER), str(SWIFT)])
    return HELPER


def frame_size(src):
    """The size of the picture as ffmpeg decodes it. A phone file can say 1920x1440 and
    decode to 1308x1744 once its rotation and crop notes are applied, so read one frame."""
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-map", "0:v:0",
                          "-frames:v", "1", "-f", "image2pipe", "-c:v", "ppm", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
    parts = out.split(maxsplit=3)
    if len(parts) < 3 or parts[0] != b"P6":
        sys.exit(f"gaze: could not read a frame from {src}")
    return int(parts[1]), int(parts[2])


def probe(src):
    info = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,codec_name,r_frame_rate,start_time",
                           "-of", "json", str(src)]))
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    num, den = (int(x) for x in video["r_frame_rate"].split("/"))
    w, h = frame_size(src)
    starts = [float(s.get("start_time") or 0) for s in (video, audio) if s]
    return {"w": w, "h": h, "fps": f"{num}/{den}",
            "audio": audio["codec_name"] if audio else None,
            "video_offset": float(video.get("start_time") or 0) - min(starts)}


def decode(src, fps, pix_fmt):
    """Every pass reads the frames the same way, so frame n is the same picture in each."""
    return subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-map", "0:v:0",
                             "-vf", f"fps={fps}", "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"],
                            stdout=subprocess.PIPE)


def measure(src, meta):
    """Pass one: every frame goes to the Vision helper and to the iris finder."""
    w, h = meta["w"], meta["h"]
    size = w * h * 4
    dec = decode(src, meta["fps"], "rgba")
    hp = subprocess.Popen([str(helper()), str(w), str(h)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    geo, heads = [], []
    while True:
        raw = dec.stdout.read(size)
        if len(raw) < size:
            break
        try:
            hp.stdin.write(raw)
            hp.stdin.flush()
        except BrokenPipeError:
            sys.exit("the Vision helper stopped early")
        line = hp.stdout.readline()
        if not line:
            sys.exit("the Vision helper stopped early")
        frame = np.frombuffer(raw, np.uint8).reshape(h, w, 4)[..., :3]
        record = json.loads(line)
        eyes = eyes_in(record, frame)
        geo.append(eyes)
        heads.append(head_pose(record, eyes))
    hp.stdin.close()
    hp.stdout.close()
    hp.wait()
    dec.stdout.close()
    dec.wait()
    return geo, heads


def head_pose(record, eyes):
    """Where the nose sits against the two eyes, in eye-to-eye distances. It moves
    when the head turns or nods, and holds still when only the eyes move."""
    nose = record.get("ns") or []
    if len(eyes) != 2 or len(nose) < 3:
        return None
    c0, c1 = sorted((e["center"] for e in eyes), key=lambda c: c[0])
    span = float(np.linalg.norm(c1 - c0))
    if span < 1:
        return None
    along = (c1 - c0) / span
    rel = np.mean(np.asarray(nose, float), axis=0) - (c0 + c1) / 2
    return np.array([rel @ along, rel @ np.array([-along[1], along[0]])]) / span


def eye(contour, pupil, frame=None):
    """Corners, size, openness and iris position of one eye, or None."""
    if len(contour) < 4 or not pupil:
        return None
    pts = np.asarray(contour, float)
    d = np.linalg.norm(pts[:, None] - pts[None], axis=2)
    i, j = np.unravel_index(np.argmax(d), d.shape)
    a, b = (pts[i], pts[j]) if pts[i][0] <= pts[j][0] else (pts[j], pts[i])
    width = float(np.linalg.norm(b - a))
    if width < 6:
        return None
    u = (b - a) / width           # along the eye, toward the right of the picture
    v = np.array([-u[1], u[0]])   # across it, toward the bottom of the picture
    center = (a + b) / 2
    across = (pts - center) @ v
    e = {"center": center, "u": u, "v": v, "width": width,
         "open": float(across.max() - across.min()) / width}
    p = np.asarray(pupil[0], float)
    if frame is not None:
        found = iris(frame, e)
        if found is not None:
            p = (p + found) / 2  # two rough reads of the same iris, averaged
    e["iris"] = p
    rel = p - center
    e["gaze"] = np.array([rel @ u, rel @ v]) / width
    return e


def iris(frame, e):
    """The middle of the dark iris inside the white of the eye: a darkness-weighted
    center of the eye opening. A second read next to Vision's own pupil point."""
    h, w = frame.shape[:2]
    reach = e["width"] * 0.6
    x0, x1 = int(max(0, e["center"][0] - reach)), int(min(w, e["center"][0] + reach + 1))
    y0, y1 = int(max(0, e["center"][1] - reach)), int(min(h, e["center"][1] + reach + 1))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    ys, xs = np.mgrid[y0:y1, x0:x1].astype(float)
    inside = opening(e, xs, ys)
    if inside.sum() < 12:
        return None
    rgb = frame[y0:y1, x0:x1].astype(float)
    lum = rgb @ np.array([0.299, 0.587, 0.114])
    vals = lum[inside]
    bright, dark = np.percentile(vals, 90), np.percentile(vals, 10)
    if bright - dark < 12:
        return None  # no contrast to read: closed, blurred or in shadow
    dark_w = np.clip((bright - lum) / (bright - dark), 0, 1) ** 3 * inside
    total = dark_w.sum()
    if total <= 0:
        return None
    return np.array([(dark_w * xs).sum() / total, (dark_w * ys).sum() / total])


def eyes_in(record, frame=None):
    return [e for e in (eye(record.get("le", []), record.get("lp"), frame),
                        eye(record.get("re", []), record.get("rp"), frame)) if e is not None]


def smooth(values, valid, k):
    """Median over k frames, then a mean over k, skipping frames with nothing measured."""
    n, half = len(values), k // 2
    med = values.copy()
    for t in range(n):
        if valid[t]:
            win = [values[s] for s in range(max(0, t - half), min(n, t + half + 1)) if valid[s]]
            med[t] = np.median(win, axis=0)
    out = med.copy()
    for t in range(n):
        if valid[t]:
            win = [med[s] for s in range(max(0, t - half), min(n, t + half + 1)) if valid[s]]
            out[t] = np.mean(win, axis=0)
    return out


def plan(geo, deadzone=DEADZONE, max_fix=MAX_FIX, fade_end=FADE_END, lift=0.0, heads=None):
    """How far to move the eyes in each frame, in eye widths, plus a summary."""
    n = len(geo)
    gaze = np.zeros((n, 2))
    opens = np.zeros(n)
    seen = np.zeros(n, bool)
    for t, eyes in enumerate(geo):
        if eyes:
            gaze[t] = np.mean([e["gaze"] for e in eyes], axis=0)  # the eyes move together
            opens[t] = np.mean([e["open"] for e in eyes])
            seen[t] = True
    fixes = np.zeros((n, 2))
    if seen.sum() < 3:
        return fixes, {"frames": n, "faces": int(seen.sum()), "moved": 0, "target": None}
    usual = float(np.median(opens[seen]))
    blink = seen & (opens < BLINK * usual)
    near = blink.copy()  # the frame either side of a blink too
    near[1:] |= blink[:-1]
    near[:-1] |= blink[1:]
    blink = near & seen
    valid = seen & ~blink
    if valid.sum() < 3:
        return fixes, {"frames": n, "faces": int(seen.sum()), "moved": 0, "target": None}
    target = np.median(gaze[valid], axis=0) - np.array([0.0, lift])
    off = smooth(gaze - target, valid, 3)
    gate = np.ones(n)
    if heads is not None:
        has = np.array([h is not None for h in heads])
        posed = valid & has
        if posed.sum() >= 3:
            pose = np.array([h if h is not None else (0.0, 0.0) for h in heads], float)
            pose = smooth(pose, has, 5)  # the nose points jitter a little frame to frame
            usual_pose = np.median(pose[posed], axis=0)
            turn = np.linalg.norm(pose - usual_pose, axis=1)
            gate = np.clip((HEAD_NONE - turn) / (HEAD_NONE - HEAD_FULL), 0, 1)
            gate[~has] = 0.0  # one eye or no nose found: the head is turned away
    for t in np.flatnonzero(valid):
        size = float(np.linalg.norm(off[t]))
        if size <= deadzone:
            continue
        # Full pull from twice the deadzone up; a ramp below that, so nothing jumps.
        pull = min(size, max_fix) * float(np.clip((size - deadzone) / deadzone, 0, 1))
        pull *= float(np.clip((fade_end - size) / (fade_end - max_fix), 0, 1))
        fixes[t] = -off[t] / size * pull * gate[t]
    # Through a short blink, carry the pull from one side to the other, so the iris
    # does not pop back to the glance for the frames around it.
    t = 0
    while t < n:
        if valid[t]:
            t += 1
            continue
        end = t
        while end < n and not valid[end]:
            end += 1
        if t > 0 and end < n and end - t <= BRIDGE and seen[t:end].all():
            for k in range(t, end):
                share = (k - t + 1) / (end - t + 1)
                fixes[k] = fixes[t - 1] * (1 - share) + fixes[end] * share
        t = end
    moved = np.linalg.norm(fixes, axis=1) > 1e-4
    return fixes, {"frames": n, "faces": int(seen.sum()), "blinks": int(blink.sum()),
                   "moved": int(moved.sum()), "head_turned": int((seen & (gate < 1)).sum()),
                   "target": [round(float(x), 4) for x in target],
                   "largest_fix": round(float(np.linalg.norm(fixes, axis=1).max()), 4)}


def eye_coords(e, xs, ys):
    """Pixel positions in eye widths: a along the eye, b across it, 0 at the middle."""
    rel = np.stack([xs - e["center"][0], ys - e["center"][1]], axis=-1)
    return rel @ e["u"] / e["width"], rel @ e["v"] / e["width"]


def opening(e, xs, ys):
    """The visible eye: inside the corners and the two lid lines."""
    a, b = eye_coords(e, xs, ys)
    half_open = max(e["open"] / 2, 0.08)
    return np.sqrt((a / 0.55) ** 2 + (b / (half_open * 1.1)) ** 2) < 0.75


def weights(e, xs, ys):
    """How much each pixel moves with the iris. The corners are bone and stay put. The
    lids ride along up and down, as real lids follow the eye, fading out before the brow
    and the cheek. A smooth ramp between, so no seam shows."""
    a, b = eye_coords(e, xs, ys)
    reach = max(e["open"] / 2, 0.08) + 0.3
    r = np.sqrt((a / 0.55) ** 2 + (b / reach) ** 2)
    m = np.clip((1.0 - r) / 0.55, 0.0, 1.0)
    return m * m * (3 - 2 * m)  # smoothstep


def warp_eye(frame, e, fix):
    """Move one iris by fix (eye widths) in place. Returns the pixels actually moved by."""
    h, w = frame.shape[:2]
    d = (fix[0] * e["u"] + fix[1] * e["v"]) * e["width"]
    size = float(np.linalg.norm(d))
    if size < 0.05:
        return 0.0
    reach = e["width"] * 0.75
    x0, x1 = int(max(0, e["center"][0] - reach)), int(min(w, e["center"][0] + reach + 1))
    y0, y1 = int(max(0, e["center"][1] - reach)), int(min(h, e["center"][1] + reach + 1))
    if x1 - x0 < 3 or y1 - y0 < 3:
        return 0.0
    ys, xs = np.mgrid[y0:y1, x0:x1].astype(float)
    wt = weights(e, xs, ys)
    # The map p -> p - d*w(p) folds where d . grad(w) reaches 1; keep it well under.
    gy, gx = np.gradient(wt)
    squeeze = float((gx * d[0] + gy * d[1]).max())
    if squeeze > MAX_FOLD:
        d *= MAX_FOLD / squeeze
    # Each output pixel takes its color from where it was before the move (inverse map).
    sx = np.clip(xs - d[0] * wt, 0, w - 1.001)
    sy = np.clip(ys - d[1] * wt, 0, h - 1.001)
    ix, iy = sx.astype(int), sy.astype(int)
    fx, fy = (sx - ix)[..., None], (sy - iy)[..., None]
    bx, by = int(ix.min()), int(iy.min())
    src = frame[by:int(iy.max()) + 2, bx:int(ix.max()) + 2].astype(np.float32)
    ix, iy = ix - bx, iy - by
    top = src[iy, ix] * (1 - fx) + src[iy, ix + 1] * fx
    bottom = src[iy + 1, ix] * (1 - fx) + src[iy + 1, ix + 1] * fx
    patch = top * (1 - fy) + bottom * fy
    frame[y0:y1, x0:x1] = np.clip(patch + 0.5, 0, 255).astype(np.uint8)
    return float(np.linalg.norm(d))


def render(src, dst, meta, geo, fixes):
    w, h = meta["w"], meta["h"]
    size = w * h * 3
    dec = decode(src, meta["fps"], "rgb24")
    enc_cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{w}x{h}", "-r", meta["fps"]]
    if meta["video_offset"] > 0.0005:
        enc_cmd += ["-itsoffset", f"{meta['video_offset']:.6f}"]
    enc_cmd += ["-i", "-", "-i", str(src), "-map", "0:v:0"]
    if meta["audio"]:
        keep = meta["audio"] in ("aac", "mp3", "alac") or Path(dst).suffix.lower() == ".mov"
        enc_cmd += ["-map", "1:a:0"] + (["-c:a", "copy"] if keep else
                                        ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"])
    enc_cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "14", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(dst)]
    enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE)
    t = 0
    while True:
        raw = dec.stdout.read(size)
        if len(raw) < size:
            break
        if t < len(fixes) and np.any(fixes[t]):
            frame = np.frombuffer(raw, np.uint8).reshape(h, w, 3).copy()
            for e in geo[t]:
                warp_eye(frame, e, fixes[t])
            raw = frame.tobytes()
        enc.stdin.write(raw)
        t += 1
    enc.stdin.close()
    dec.stdout.close()
    if enc.wait() or dec.wait():
        sys.exit("gaze: the encode failed")
    return t


def correct(src, dst, deadzone=DEADZONE, max_fix=MAX_FIX, fade_end=FADE_END, lift=0.0):
    meta = probe(src)
    geo, heads = measure(src, meta)
    fixes, summary = plan(geo, deadzone, max_fix, fade_end, lift, heads)
    summary["written"] = render(src, dst, meta, geo, fixes)
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    ap.add_argument("--deadzone", type=float, default=DEADZONE)
    ap.add_argument("--max-fix", type=float, default=MAX_FIX)
    ap.add_argument("--fade-end", type=float, default=FADE_END)
    ap.add_argument("--lift", type=float, default=0.0,
                    help="raise the target by this many eye widths (prompter under the lens)")
    args = ap.parse_args()
    if not args.deadzone < args.max_fix < args.fade_end:
        sys.exit("--deadzone, --max-fix and --fade-end must rise in that order")
    summary = correct(Path(args.src).expanduser(), Path(args.dst).expanduser(),
                      args.deadzone, args.max_fix, args.fade_end, args.lift)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
