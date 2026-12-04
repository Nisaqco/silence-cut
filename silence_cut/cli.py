"""silence-cut: tighten talking-head videos by removing pauses, with filters for noisy rooms and cars."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

from . import __version__
from .core import (apply_drops, apply_end, apply_pauses, parse_silences,
                   speech_segments, total)

PRESETS = {
    # quiet room or studio
    "room": dict(noise="-32dB", min=0.25, pad=0.10, minseg=0.25, pre=""),
    # phone recorded in a parked car: engine/AC hum sits around -25 dB, so filter
    # the detection signal to the voice band before looking for pauses
    "car": dict(noise="-26dB", min=0.22, pad=0.08, minseg=0.12,
                pre="highpass=f=300,lowpass=f=6000"),
}


def need(tool: str) -> None:
    if shutil.which(tool) is None:
        sys.exit(f"silence-cut: '{tool}' not found on PATH. Install ffmpeg first.")


def probe_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def detect(path: str, noise: str, min_silence: float, pre: str) -> str:
    af = (pre + "," if pre else "") + f"silencedetect=noise={noise}:d={min_silence}"
    return subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", af, "-f", "null", "-"],
        capture_output=True, text=True).stderr


def has_video(path: str) -> bool:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=index",
         "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return bool(out.strip())


def render(src: str, segments: list[list[float]], dst: str) -> None:
    """Cut the source to the kept segments with one ffmpeg pass (frame-accurate re-encode)."""
    video = has_video(src)
    parts, labels = [], []
    for i, (s, e) in enumerate(segments):
        if video:
            parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[a{i}]")
        labels.append((f"[v{i}]" if video else "") + f"[a{i}]")
    n = len(segments)
    parts.append("".join(labels) + f"concat=n={n}:v={1 if video else 0}:a=1"
                 + ("[v][a]" if video else "[a]"))
    graph = ";".join(parts)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", src,
           "-filter_complex", graph]
    if video:
        cmd += ["-map", "[v]", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                "-pix_fmt", "yuv420p"]
    cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", dst]
    subprocess.run(cmd, check=True)


def parse_range(text: str) -> tuple[float, float]:
    a, b = text.split("-", 1)
    return float(a), float(b)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="silence-cut",
        description="Remove pauses from a talking-head video or voice track. "
                    "Writes a cut plan (JSON) and, with --render, the cut file.")
    p.add_argument("input", help="video or audio file")
    p.add_argument("--preset", choices=sorted(PRESETS), default="room",
                   help="starting settings: 'room' (default) or 'car' for noisy car recordings")
    p.add_argument("--noise", help="silence threshold, e.g. -32dB")
    p.add_argument("--min", type=float, help="shortest pause to remove, seconds")
    p.add_argument("--pad", type=float, help="breath kept on each side of speech, seconds")
    p.add_argument("--minseg", type=float, help="drop speech pieces shorter than this, seconds")
    p.add_argument("--pre", help="ffmpeg audio filter applied to detection only, "
                                 "e.g. 'highpass=f=300' (the cut uses the original audio)")
    p.add_argument("--drop", action="append", type=parse_range, default=[], metavar="START-END",
                   help="remove this source range entirely (repeatable), e.g. --drop 33.9-44.0")
    p.add_argument("--end", type=float, help="ignore everything after this source time")
    p.add_argument("--pause", action="append", type=float, default=[], metavar="T",
                   help="keep a 0.5 s pause before the word starting at source time T (repeatable)")
    p.add_argument("--json", dest="json_out", help="where to write the cut plan "
                                                   "(default: <input>.cut.json)")
    p.add_argument("--render", metavar="OUT", help="also write the cut video/audio here")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    need("ffmpeg"); need("ffprobe")
    if not os.path.exists(args.input):
        sys.exit(f"silence-cut: no such file: {args.input}")

    cfg = dict(PRESETS[args.preset])
    for key in ("noise", "min", "pad", "minseg", "pre"):
        if getattr(args, key) is not None:
            cfg[key] = getattr(args, key)

    duration = probe_duration(args.input)
    silences = parse_silences(detect(args.input, cfg["noise"], cfg["min"], cfg["pre"]), duration)
    segs = speech_segments(silences, duration, pad=cfg["pad"], min_seg=cfg["minseg"])
    segs = apply_drops(segs, args.drop)
    segs = apply_end(segs, args.end)
    segs = apply_pauses(segs, args.pause)

    kept = total(segs)
    plan = {"source": os.path.abspath(args.input), "src_dur": round(duration, 3),
            "total": round(kept, 3), "settings": cfg,
            "keep": [[round(s, 3), round(e, 3)] for s, e in segs]}
    out = args.json_out or os.path.splitext(args.input)[0] + ".cut.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=1)

    print(f"segments={len(segs)}  kept={kept:.2f}s  removed={duration - kept:.2f}s of {duration:.2f}s")
    for s, e in segs:
        print(f"  {s:7.2f} -> {e:7.2f}  ({e - s:5.2f})")
    print(f"plan: {out}")

    if not segs:
        print("silence-cut: nothing left to keep. Try a lower --noise (e.g. -40dB) "
              "or --preset car.", file=sys.stderr)
        return 1
    if args.render:
        render(args.input, segs, args.render)
        print(f"rendered: {args.render}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
