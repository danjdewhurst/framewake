"""Run with python3 -IB release/test_show.py FIREFLY_PATH ASSIST_JSON_PATH."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


RETRY = Path(__file__).resolve().parents[1] / "starter" / "retry.py"
LIMIT = 8 * 1024 * 1024


def encode(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def invalid(data):
    obj = json.loads(data)
    facts = obj["comparison"]
    for key, value in facts.items():
        wrong = value + 1 if isinstance(value, int) else "requested.y"
        yield f"stale {key}", encode({**obj, "comparison": {**facts, key: wrong}})
    for key, value in (("unmatched", False), ("first", float(facts["first"]))):
        yield f"wrong type for {key}", encode({**obj, "comparison": {**facts, key: value}})

    yield "boolean version", encode({**obj, "evidence": True})
    yield "unknown course", encode({**obj, "course": 2})
    yield "extra field", encode({**obj, "end": len(obj["baseline"])})
    flight = obj["flight"]
    yield "changed input", encode({**obj, "flight": {**flight, "inputs": "U" + flight["inputs"][1:]}})
    yield "fork after divergence", encode({**obj, "fork": facts["first"]})
    yield "short baseline", encode({**obj, "baseline": obj["baseline"][:-1]})
    yield "unfinished candidate", encode({**obj, "candidate": obj["candidate"][:-1]})

    # The last common boundary already differs, so these edits leave the
    # first difference and counts intact. The reader must check the ticks.
    last = obj["candidate"][-1]
    for key, value in (("score", 2), ("status", "lost"), ("boundary", 0), ("extra", 0),
                       ("input", {"up": 0, "down": False}),
                       ("requested", {"x": 0, "y": 2})):
        obj["candidate"][-1] = {**last, key: value}
        yield f"bad candidate {key}", encode(obj)
    obj["candidate"][-1] = last
    last["after"]["position"]["y"] += 3
    yield "inconsistent displacement", encode(obj)
    last["requested"]["y"] = last["resolved"]["y"] = 3
    yield "illegal vertical speed", encode(obj)

    obj = json.loads(data)
    events = obj["baseline"][-1]["events"]
    contact, loss = events
    events.pop()
    yield "missing loss response", encode(obj)
    events.append(loss)
    loss["target"]["motion"]["x"] += 1
    yield "mismatched target", encode(obj)
    loss["target"] = contact["target"]
    pickup = next(t for t in obj["baseline"][:-1] if t["events"])
    contact["target"]["index"] = pickup["events"][0]["target"]["index"]
    yield "removed target reused", encode(obj)

    compact = encode(json.loads(data))
    yield "duplicate version", b'{"evidence":1,' + compact[1:]
    yield "escaped duplicate", compact.replace(b'"up":', br'"\u0075p":false,"up":', 1)
    yield "leading zero", compact.replace(b'"course":1', b'"course":01', 1)
    yield "truncated", compact[:-1]
    yield "trailing value", compact + b"{}"
    yield "embedded NUL", compact + b"\0"
    yield "surplus nesting", b"[" * 4096 + compact + b"]" * 4096
    yield "invalid UTF-8", compact.replace(b"ready", b"\xff", 1)
    yield "exponent in position", compact.replace(b'"y":104', b'"y":104e0', 1)
    yield "wide fork", compact.replace(b'"fork":137', b'"fork":4294967433', 1)
    yield "over limit", data.ljust(LIMIT + 1)


def main(executable, fixture):
    data = fixture.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root / "saved evidence.json"

        def check(name, file=path, *, valid=False):
            if valid:
                expected = subprocess.check_output([sys.executable, "-IB", RETRY, "--show", file],
                                                   cwd=root, timeout=10)
            result = subprocess.run([executable, "--show", file], cwd=root, timeout=10,
                                    stdin=subprocess.DEVNULL, capture_output=True)
            if valid:
                assert result.returncode == 0 and result.stdout == expected, (name, result, expected)
            else:
                assert result.returncode > 0 and not result.stdout, (name, result)

        path.write_bytes(data)
        check("assist", valid=True)
        link = root / "link"
        link.symlink_to(path)
        check("symlink", link)
        check("directory", root)
        check("missing", root / "missing")
        fifo = root / "pipe"
        os.mkfifo(fifo)
        check("FIFO", fifo)

        reordered = json.loads(data, object_pairs_hook=lambda pairs: dict(reversed(pairs)))
        escaped = json.dumps(reordered, indent=1).replace('"fork"', r'"f\u006frk"')
        path.write_text(escaped.replace('"ready"', r'"r\u0065ady"'))
        check("reordered and escaped", valid=True)

        equal = json.loads(data)
        equal["candidate"] = equal["baseline"]
        equal["comparison"] = dict(first=None, last=None, field=None, left=None, right=None,
                                   differing=0, unmatched=0)
        path.write_bytes(encode(equal))
        check("equal traces", valid=True)
        path.write_bytes(encode(equal).replace(b'"left":null', b'"right":null'))
        check("missing left hidden by duplicate null")
        path.write_bytes(encode(equal).replace(b'"score":0', b'"score":-0'))
        check("signed zero", valid=True)
        path.write_bytes(data.ljust(LIMIT))
        check("at limit", valid=True)

        # A contact and its response can agree about a box far outside
        # the course. Recompute each contact instead of trusting the pair.
        misplaced = json.loads(data)
        for event in misplaced["baseline"][-1]["events"]:
            event["target"]["actor"]["position"]["x"] += 100
        path.write_bytes(encode(misplaced))
        check("impossible contact")

        def trace(inputs):
            path.write_bytes(encode(dict(firefly=1, inputs=inputs)))
            return json.loads(subprocess.check_output(
                [executable, "--baseline", path, "0"], cwd=root, timeout=10))["ticks"]

        def trial(inputs, motion, fork, first, last, left, right, count):
            baseline = trace(inputs)
            candidate = trace(motion)
            for tick, original in zip(candidate, baseline):
                tick["input"] = original["input"]
            return dict(evidence=1, course=1, flight=dict(firefly=1, inputs=inputs),
                        fork=fork, baseline=baseline, candidate=candidate,
                        comparison=dict(first=first, last=last, field="after.position.y",
                                        left=left, right=right, differing=count,
                                        unmatched=len(baseline) - len(candidate)))

        # The second displacement cancels the first. It still changes
        # the report for that tick. At boundary three the reports agree.
        path.write_bytes(encode(trial("B..", "DU.", 0, 1, 2, 104, 106, 2)))
        check("rejoined after two reports", valid=True)

        demo = json.loads(subprocess.check_output([executable, "--demo"], timeout=10))
        short = trial(demo["inputs"], "." * 144, 90, 91, 144, 102, 104, 54)
        path.write_bytes(encode(short))
        check("loss before the baseline wins", valid=True)
        short["baseline"][-1]["events"] = []
        path.write_bytes(encode(short))
        check("baseline changed after the loss")

        for name, contents in invalid(data):
            path.write_bytes(contents)
            check(name)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions for the evidence test")
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
