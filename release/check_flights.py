"""Check two Firefly --device benchmark logs without starting a player."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


# Pin the complete climb.json shipped with the Linux kit, including its newline.
DEMO = "bd747ffeed8166f21e65eabcaf3fe937741ed44896525c50c8ba320610565b95"
LIMIT_NS = 16_670_000
NAMES = {"sdl_version", "video_driver", "audio_driver", "renderer"}
METRICS = {"window_width", "window_height", "output_width", "output_height",
           "display_index", "display_width", "display_height", "refresh_hz"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path, *, allow_empty=False):
    require(path.is_file(), f"missing file {path}")
    with path.open("rb") as stream:
        data = stream.read(65537)
    require(len(data) <= 65536 and (allow_empty or data), f"empty or oversized file {path}")
    return data


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate observation key")
    return obj


def number(token):
    require(re.fullmatch(r"0|[1-9][0-9]{0,19}", token), "expected an unsigned count")
    value = int(token)
    require(value < 2**64, "count out of range")
    return value


def fields(line, prefix, names):
    require(line.startswith(prefix), f"expected {prefix.strip()}")
    tokens = line[len(prefix):].split(" ")
    require(len(tokens) == len(names), "missing or extra fields")
    for name, token in zip(names, tokens):
        key, sep, value = token.partition("=")
        require(sep and key == name, f"expected {name}")
        yield number(value)


def timing(line, flight, reference=None):
    work = reference is None
    label = "work" if work else "present_intervals"
    names = ["samples", "median_ns", "p99_ns", "max_ns", "max_boundary", "over_budget"]
    if work:
        names.append("missed_deadlines")
    n, median, p99, peak, boundary, over, *missed = fields(line, f"flight={flight} {label} ", names)
    require(n == (1200 if work else 1199), f"wrong {label} sample count")
    require(1201 - n <= boundary <= 1200, f"impossible {label} peak boundary")
    require(median <= p99 <= peak and over <= n, f"inconsistent {label} statistics")
    # Nearest-rank p99 leaves exactly floor(n / 100) samples above the rank.
    require((p99 > LIMIT_NS) == (over > n // 100) and (peak > LIMIT_NS) == (over > 0),
            f"inconsistent {label} over-budget count")
    # For an even sample count exactly half can exceed the limit on either side
    # of the median, because the player averages the two central samples.
    if 2 * over != n:
        require((median > LIMIT_NS) == (2 * over > n), f"inconsistent {label} median")
    # The player reports the first occurrence. A rank already at the
    # maximum leaves no room for all the maxima to occur later.
    first = 1201 - n
    if peak == p99:
        require(boundary < first + n - n // 100, f"inconsistent {label} first peak")
    if peak == median:
        require(boundary < first + (n + 1) // 2, f"inconsistent {label} median peak")
    # The peak cannot finish before the corresponding scheduled start plus
    # its duration. Every subsequent return also misses any earlier deadline.
    # Interval i starts at return i-1, no earlier than slot i-1's release.
    start = (boundary - (1 if work else 2)) * 1_000_000_000 // 60
    last = min(1200, (60 * (start + peak) - 1) // 1_000_000_000)
    late = max(0, last - boundary + 1)
    if work:
        # Starts cannot be early. Even the longest slot at 60 Hz is shorter
        # than the rounded work budget. A late start can add further misses.
        slot = (1_000_000_000 + 59) // 60
        minimum = max(late, over, n // 2 if median > slot else 0,
                      n // 100 + 1 if p99 > slot else 0, int(peak > slot))
        require(minimum <= missed[0] <= n, "inconsistent deadline count")
        require(p99 <= LIMIT_NS, "work p99 exceeds 16.67 ms")
        return peak, boundary, p99, over, missed[0]

    # Each gap includes work on the ending boundary. Only the first work
    # sample has no matching gap. Both nearest-rank p99s use rank 1188.
    work_peak, first_peak, work_p99, work_over, misses = reference
    require(first_peak == 1 or peak > work_peak or (peak == work_peak and boundary <= first_peak),
            "work peak exceeds presentation intervals")
    require(p99 >= work_p99 and over + 1 >= work_over, "intervals exclude measured work")
    require(late <= misses, "interval peak exceeds reported deadline misses")
    # One of the first misses+1 returns was on time unless all missed.
    # The last return cannot precede the release of slot 1200. Bound the
    # total gap time above using the three sorted ranges in the report.
    if misses < 1200:
        required = 1199 * 1_000_000_000 // 60 - (misses + 1) * 1_000_000_000 // 60
        require(600 * median + 588 * p99 + 11 * peak >= required,
                "intervals too short for the schedule")


def summary(line, flight, paced, redraws):
    counts = re.fullmatch(
        rf"flight={flight} ticks=1200 presentations=([0-9]+) ticks_per_present="
        r"0:([0-9]+),1:([0-9]+),2:([0-9]+),3:([0-9]+),4:([0-9]+) "
        r"boundaries=1201 dropped_ticks=0 audio_overflows=0 heap_allocs=0 "
        r"heap_bytes=0 buffer_copies=0 passed=true", line)
    require(counts, "expected a successful flight with all counters present")
    frames, *bins = map(number, counts.groups())
    require(sum(bins) == frames and sum(i * b for i, b in enumerate(bins)) == 1200,
            "presentation histogram disagrees with the totals")
    if paced:
        require(frames == bins[1] == 1200, "expected one tick per paced presentation")
    else:
        require(1 <= bins[0] <= 1 + redraws, "inconsistent initial draw or redraw count")


def observation(line, flight, known, unknown):
    label, sep, data = line.partition(" data=")
    tag = re.fullmatch(rf"device flight={flight} driver=(dummy|unverified) redraw_requests=([0-9]+)", label)
    require(sep and tag, "expected --device observations")
    require(tag[1] != "dummy", "dummy driver")
    pair = json.loads(data, object_pairs_hook=unique)
    require(type(pair) is dict and pair.keys() == {"start", "end"}, "missing device pair")
    for edge, sample in pair.items():
        if sample is None:
            unknown.add("device observations")
            continue
        require(type(sample) is dict and sample.keys() - {"keyboard_focus"} == NAMES | METRICS,
                f"invalid {edge} device fields")
        # Older player versions did not sample window focus.
        focus = sample.get("keyboard_focus")
        if focus is None:
            unknown.add("keyboard_focus")
        else:
            require(focus is True, f"keyboard focus not held at {edge}")
        for name in sorted(NAMES | METRICS):
            value = sample[name]
            if value is None:
                unknown.add(name)
                continue
            if name in NAMES:
                require(type(value) is str and value.strip(), f"invalid {name}")
                if name == "sdl_version":
                    version = re.fullmatch(r"2\.([0-9]{1,3})\.([0-9]{1,3})", value)
                    require(version, "expected an SDL 2.x version")
                    minor, patch = map(number, version.groups())
                    require(max(minor, patch) <= 255 and (minor, patch) >= (0, 18),
                            "expected SDL 2.0.18 or later in the 2.x series")
                if name in {"audio_driver", "video_driver"}:
                    require(value.strip().lower() not in {"dummy", "offscreen", "disk"}, f"non-device {name}")
            else:
                minimum = 0 if name == "display_index" else 1
                require(type(value) is int and minimum <= value < 2**31, f"invalid {name}")
                if name == "refresh_hz":
                    require(value >= 60, "display below 60 Hz")
            require(known.setdefault(name, value) == value, f"{name} changed at {edge}")
    return number(tag[2])


def inspect(folder):
    known, unknown = {}, set()
    for mode in ("paced", "normal"):
        # A warm-up overflow can fail the process despite three passing rows.
        status = read(folder / f"{mode}.status")
        require(re.fullmatch(rb"(0|[1-9][0-9]{0,2})\n", status) and int(status) < 256,
                f"invalid {mode}.status")
        require(int(status) == 0, f"{mode} exited {int(status)}. Check {mode}.err")
        require(not read(folder / f"{mode}.err", allow_empty=True), f"inspect {mode}.err before retrying")
    for mode in ("paced", "normal"):
        rows = iter(read(folder / f"{mode}.out").decode().split("\n"))
        expected = f"mode={mode} sha256={DEMO} warmup=1 flights=3"
        require(next(rows) == expected, f"{mode} header or recording digest mismatch")
        for flight in range(4):
            try:
                redraws = observation(next(rows, ""), flight, known, unknown)
                print(f"{mode} flight={flight} redraw_requests={redraws}")
                if flight == 0:
                    continue
                if mode == "paced":
                    work, gaps = next(rows, ""), next(rows, "")
                    measured = timing(work, flight)
                    timing(gaps, flight, measured)
                    print(work)
                    print(gaps)
                line = next(rows, "")
                summary(line, flight, mode == "paced", redraws)
                print(line)
            except (ValueError, RecursionError) as error:
                raise ValueError(f"{mode} flight {flight}: {error}") from error
        require(list(rows) == [""], f"extra or incomplete {mode} output")
    print(f"sha256={DEMO} observed={json.dumps(known, sort_keys=True)}")
    return unknown


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("logs", type=Path)
    args = parser.parse_args()
    try:
        digest = hashlib.sha256(read(args.recording)).hexdigest()
        require(digest == DEMO, "expected the Linux kit's unmodified climb.json")
        unknown = inspect(args.logs)
    except (OSError, ValueError) as error:
        print(f"Check failed: {error}", file=sys.stderr)
        return 1
    print("Verify physical hardware, focus, keyboard, resize, sound, presentation and Chrome separately.")
    if unknown:
        print("Missing observations: " + ", ".join(sorted(unknown)), file=sys.stderr)
        return 3
    print("Both reports meet the recorded work budget. Cadence and deadlines are separate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
