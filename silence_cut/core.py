"""Pure cut-plan logic: no ffmpeg calls here, so it is easy to test."""
from __future__ import annotations

import re
from typing import Iterable

Segment = list[float]  # [start, end] in source seconds


def parse_silences(ffmpeg_stderr: str, duration: float) -> list[tuple[float, float]]:
    """Read ffmpeg `silencedetect` output into (start, end) pairs."""
    silences: list[tuple[float, float]] = []
    start: float | None = None
    for m in re.finditer(r"silence_(start|end): (-?[0-9.]+)", ffmpeg_stderr):
        kind, value = m.group(1), max(0.0, float(m.group(2)))
        if kind == "start":
            start = value
        else:
            silences.append((start if start is not None else 0.0, value))
            start = None
    if start is not None:  # file ends while silent
        silences.append((start, duration))
    return silences


def speech_segments(silences: Iterable[tuple[float, float]], duration: float,
                    pad: float = 0.10, min_seg: float = 0.25, join_gap: float = 0.05) -> list[Segment]:
    """Invert silences into speech, pad each side, merge near-touching pieces, drop tiny ones."""
    keep: list[Segment] = []
    cur = 0.0
    for s, e in silences:
        if s - cur > 0.01:
            keep.append([cur, s])
        cur = e
    if duration - cur > 0.01:
        keep.append([cur, duration])

    padded = [[max(0.0, s - pad), min(duration, e + pad)] for s, e in keep]
    merged: list[Segment] = []
    for seg in padded:
        if merged and seg[0] - merged[-1][1] < join_gap:
            merged[-1][1] = max(merged[-1][1], seg[1])
        else:
            merged.append(seg)
    return [seg for seg in merged if seg[1] - seg[0] >= min_seg]


def apply_drops(segments: list[Segment], drops: Iterable[tuple[float, float]],
                tolerance: float = 0.25) -> list[Segment]:
    """Remove source ranges entirely (a retake, an 'umm', a cut-off start)."""
    for d0, d1 in drops:
        out: list[Segment] = []
        for s, e in segments:
            if e <= d0 or s >= d1:
                out.append([s, e])
                continue
            if s < d0 - tolerance:
                out.append([s, d0])
            if e > d1 + tolerance:
                out.append([d1, e])
        segments = out
    return segments


def apply_end(segments: list[Segment], end: float | None) -> list[Segment]:
    """Cut everything after `end` (movement or silence after the last word)."""
    if end is None:
        return segments
    return [[s, min(e, end)] for s, e in segments if s < end]


def apply_pauses(segments: list[Segment], pauses: Iterable[float],
                 length: float = 0.5, join_gap: float = 0.05) -> list[Segment]:
    """Keep a deliberate pause of `length` seconds before a word that starts at source time T."""
    segments = [list(s) for s in segments]
    for t in pauses:
        for i, (s, e) in enumerate(segments):
            if s - 1.5 <= t <= e and s > t - length:
                prev_end = segments[i - 1][1] if i else 0.0
                segments[i][0] = max(prev_end, t - length)
                if i and segments[i][0] - segments[i - 1][1] < join_gap:
                    segments[i - 1][1] = segments[i][1]
                    segments.pop(i)
                break
    return segments


def total(segments: list[Segment]) -> float:
    return sum(e - s for s, e in segments)
