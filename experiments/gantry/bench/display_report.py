"""Validate and summarize one trusted Gantry display timing report."""
import argparse
import json
import math
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024
MAX_FRAMES = 32768
WARMUP = 60
TICKS = 1286
TICK_MS = 1000 / 60
EXPECTED = {"version": 1, "verified_ticks": TICKS, "cells": 31, "status": 3}
FIELDS = EXPECTED.keys() | {"host", "renderer", "context", "width", "height",
                            "double_buffer", "samples", "swap_interval", "frames"}


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON field")
    return obj


def validate(report):
    if not isinstance(report, dict) or report.keys() != FIELDS:
        raise ValueError("expected display report v1 fields")
    for name, expected in EXPECTED.items():
        if type(report[name]) is not int or report[name] != expected:
            raise ValueError(f"expected {name} = {expected}")
    for name in ("renderer", "context"):
        if not isinstance(report[name], str) or not report[name].strip():
            raise ValueError(f"missing {name}")
    if report["host"] not in ("linux", "web"):
        raise ValueError("unknown host")
    linux = report["host"] == "linux"
    buffered, samples = report["double_buffer"], report["samples"]
    if (linux and type(buffered) is not bool) or (not linux and buffered is not None):
        raise ValueError("invalid buffering mode")
    if type(samples) is not int or samples < 0:
        raise ValueError("invalid drawing sample count")
    w, h = report["width"], report["height"]
    if type(w) is not int or type(h) is not int or not (
        (w, h) in ((1280, 720), (1920, 1080)) if linux else 1 <= w <= 1920 and 1 <= h <= 1080
    ):
        raise ValueError("invalid surface dimensions")
    swap = report["swap_interval"]
    if swap is not None and (not linux or type(swap) is not int):
        raise ValueError("invalid swap_interval")

    frames = report["frames"]
    if not isinstance(frames, list) or not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError("invalid frame count")
    previous = 0
    prior_work = 0.0
    elapsed = 0.0
    for i, row in enumerate(frames):
        if not isinstance(row, list) or len(row) != 5:
            raise ValueError(f"frame {i}: expected five entries")
        boundary, interval, host_ms, swap_ms, gpu_ms = row
        limit = 8 if linux else (12 if i else 0)
        if (type(boundary) is not int or previous == TICKS or
                not previous <= boundary <= min(previous + limit, TICKS)):
            raise ValueError(f"frame {i}: invalid boundary")
        previous = boundary
        if (interval is None) != (i == 0) or (swap_ms is not None) != linux:
            raise ValueError(f"frame {i}: unexpected interval or swap availability")
        for value in (interval, host_ms, swap_ms, gpu_ms):
            if value is None:
                continue
            if type(value) not in (int, float) or not 0 <= value <= 90000:
                raise ValueError(f"frame {i}: invalid duration")
        if host_ms is None:
            raise ValueError(f"frame {i}: missing host time")
        if i:
            # The next frame cannot start before submission and swap finish.
            # Linux rounds each reported duration to six decimal places.
            if interval + 0.000002 < prior_work:
                raise ValueError(f"frame {i}: overlapping host work")
            elapsed += interval
        prior_work = host_ms + (swap_ms or 0)
    if previous != TICKS:
        raise ValueError("incomplete run")
    # Frame starts and simulation clocks sample at different points. Allow
    # startup skew and extra elapsed time when bounded catch-up leaves debt.
    if elapsed < 0.95 * TICKS * TICK_MS or elapsed + prior_work > 90001:
        raise ValueError("implausible elapsed time for 1286 ticks at 60 Hz")


def summarize(report):
    validate(report)
    frames = report["frames"]
    measured = frames[WARMUP:]
    swap = report["swap_interval"]
    print("Host timing only. No physical display or GPU qualification.")
    print(report["host"], "renderer", report["renderer"], "context", report["context"])
    print(f"surface {report['width']}x{report['height']}, swap interval",
          swap if swap is not None else "unavailable")
    buffering = {None: "browser", False: "single", True: "double"}
    print(f"buffering {buffering[report['double_buffer']]}, GL samples {report['samples']}")
    print(f"verified ticks {report['verified_ticks']}, cell mask {report['cells']}, "
          f"boundaries {frames[0][0]}..{frames[-1][0]}")
    print(f"{len(frames)} frames, {WARMUP} discarded, {len(measured)} measured")
    print("Milliseconds (nearest rank)")
    for column, name in enumerate(("interval", "host through submission", "swap", "GPU"), 1):
        values = sorted(row[column] for row in measured if row[column] is not None)
        n = len(values)
        stats = "unavailable"
        if n:
            stats = (f"median {values[(n-1)//2]:.3f} "
                     f"p95 {values[math.ceil(.95*n)-1]:.3f} max {values[-1]:.3f}")
        print(f"{name} {n}/{len(measured)} {stats}")
    print("intervals over 1000/60 ms", sum(row[1] > TICK_MS for row in measured))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, metavar="PATH")
    args = parser.parse_args()
    try:
        with args.path.open("rb") as source:
            data = source.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("report exceeds 8 MiB")
        summarize(json.loads(data.decode("utf-8"), object_pairs_hook=unique_object))
    except (OSError, ValueError, OverflowError, RecursionError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
