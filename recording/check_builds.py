"""Offline integration check. Only the temporary copy changes game code."""

import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("engine", "inspection", "minimal/game", "recording", "recording/pond",
            "scenes", "doors", "doors/cli", "crossing", "draw", "sound", "minimal/scene")


def build(root, entry, path):
    subprocess.run(["blood", "build", entry, "--release", "-o", path], cwd=root,
                   check=True, timeout=180)
    return path


def change(path, old, new):
    source = path.read_text()
    if source.count(old) != 1:
        raise SystemExit(f"Expected one occurrence of {old!r} in {path}")
    path.write_text(source.replace(old, new))


def invoke(exe, *args, data=b"", refused=False):
    result = subprocess.run([exe, *map(str, args)], input=data, capture_output=True, timeout=5)
    if refused:
        assert result.returncode == 1 and not result.stdout, (args, result)
    else:
        assert result.returncode == 0, (args, result.stderr)
    return result.stdout


def read(exe, data, boundary):
    return json.loads(invoke(exe, "read", boundary, data=data))


def check_replay(exe, data, i, old, build):
    reconstructed = json.loads(invoke(exe, "seek", i, data=data))
    assert reconstructed["current"]["build"] == build
    assert reconstructed["checked_through"] == old["end"]
    assert reconstructed["unknown"] == dict(fields=0, events=0, snapshots=117)
    assert reconstructed["boundary"] == i and reconstructed["reconstructed"] == old["rows"]


def expected_facts():
    def change(kind, serial):
        return {kind: {"0": dict(birth_run=1, serial=serial)}}

    def event(kind, serial):
        return {"Event": dict(kind=kind, entity=dict(birth_run=1, serial=serial), value=1)}

    return {
        0: [change("Created", serial) for serial in (1, 11, 12, 13)],
        26: [event(1, 11), change("Created", 14)],
        40: [change("Removed", 14)],
        72: [event(1, 12), change("Created", 15)],
        92: [change("Removed", 15)],
        124: [event(1, 13), change("Created", 16), event(2, 1)],
    }


def check(first, second, inspect, out):
    original = invoke(first, "record")
    current = invoke(second, "record")
    assert original != current
    (out / "original.fwrn").write_bytes(original)
    end = read(first, original, 0)["end"]
    assert end == 124
    facts = expected_facts()
    changes = {}
    snapshots = []
    for i in range(end + 1):
        old = read(first, original, i)
        assert read(second, original, i) == old
        assert old["at"]["version"]["build"] == 1
        assert old["fields"] == old["events"] == "captured"
        new = read(second, current, i)
        assert new["at"]["version"]["build"] == 2
        for key in ("rows", "incoming", "facts", "snapshot"):
            assert old[key] == new[key], (i, key)
        # The independent inspector uses ordinary Mote without the pulse.
        expected = json.loads(invoke(inspect, "mote", i))
        ordered = sorted(expected["rows"], key=lambda row: (
            row["entity"]["birth_run"], row["entity"]["serial"], row["field"]))
        assert len(ordered) == 12 and old["rows"][:12] == ordered, i
        assert old["facts"] == facts.get(i, []), (i, old["facts"])
        check_replay(second, original, i, old, 2)
        if old["snapshot"]:
            snapshots.append(i)
        for fact in old["facts"]:
            for kind in ("Created", "Removed"):
                if kind in fact:
                    changes.setdefault(i, []).append((kind, fact[kind]["0"]["serial"]))

    # Both trials turn left once. Only the second executable moves left
    # one pixel instead of two. Its original-route replay never turns left.
    a = invoke(first, "fork", 71, 2, data=original)
    b = invoke(second, "fork", 71, 3, data=original)
    (out / "first-trial.fwrn").write_bytes(a)
    (out / "second-trial.fwrn").write_bytes(b)
    changed = []
    for i in range(end + 1):
        left, right = read(second, a, i), read(first, b, i)
        assert left == read(first, a, i) and right == read(second, b, i)
        check_replay(first, a, i, left, 1)
        check_replay(second, b, i, right, 2)
        assert left["incoming"] == right["incoming"]
        assert right["at"]["run"] == (1 if i <= 71 else 3)
        assert right["at"]["version"]["build"] == (1 if i <= 71 else 2)
        if left["rows"][0] != right["rows"][0]:
            changed.append(i)
    assert changed == list(range(72, end + 1))
    positions = [read(second, data, 72)["rows"][0]["value"]["I32"]["0"] for data in (a, b)]
    assert positions == [164, 165]
    # A difference after the requested boundary still blocks publication.
    invoke(second, "seek", 1, data=a, refused=True)
    invoke(second, "fork", 1, 4, data=a, refused=True)
    invoke(first, "seek", 1, data=b, refused=True)

    incompatible = bytearray(original)
    struct.pack_into("<I", incompatible, 20, 2)
    struct.pack_into("<I", incompatible, len(incompatible)-4, zlib.crc32(incompatible[:-4]))
    assert read(second, incompatible, 124)["rows"] == read(first, original, 124)["rows"]
    invoke(second, "seek", 1, data=incompatible, refused=True)
    for bad in (original[:-1], original + b"x", original[:-5] + b"!" + original[-4:]):
        invoke(second, "read", 0, data=bad, refused=True)
        invoke(second, "seek", 0, data=bad, refused=True)
    assert (out / "original.fwrn").read_bytes() == original
    report = dict(bytes=len(original), checked_through=end, snapshots=snapshots,
                  lifecycle=changes, first_changed_x=changed[0], x_at_72=positions,
                  last_changed_x=changed[-1], changed_x_count=len(changed))
    result = json.dumps(report, indent=2)
    (out / "report.json").write_text(result + "\n")
    print(result)


def check_levels(work, out):
    # A caller can forget to bump the content revision. Move only the
    # second spawn. All inputs still work and the final states agree.
    original = build(work, "doorway.main", work / "doors-original")
    change(work / "doors/mote.blood", "x: 256, y: 92", "x: 258, y: 92")
    change(work / "doors/crossing.blood", "x: 294, y: 144", "x: 297, y: 144")
    moved = build(work, "doorway.main", work / "doors-moved")
    results = {}
    for game, door, end in (("mote", 40, 137), ("crossing", 56, 177)):
        first = invoke(original, game, "record")
        second = invoke(moved, game, "record", "art-first")
        a = list(map(json.loads, invoke(original, game, "trace", data=first).splitlines()))
        b = list(map(json.loads, invoke(moved, game, "trace", data=second).splitlines()))
        assert len(a) == len(b) == end+1
        assert all(x["inputs"] == y["inputs"] for x, y in zip(a, b))
        rows = [i for i in range(end+1) if a[i]["rows"] != b[i]["rows"]]
        facts = [i for i in range(end+1) if a[i]["facts"] != b[i]["facts"]]
        assert rows == list(range(door+1, door+56)), (game, rows)
        assert facts == ([59, 60] if game == "mote" else []), (game, facts)
        assert a[0] == b[0] and a[end] == b[end]
        # The prefix can change executable. A disagreement anywhere in
        # the original future must still block a seek or an early fork.
        for source, other, run in ((original, moved, first), (moved, original, second)):
            prefix = invoke(source, game, "fork", door, 2, data=run)
            assert invoke(other, game, "trace", data=prefix) == invoke(source, game, "trace", data=prefix)
            invoke(other, game, "seek", 0, data=run, refused=True)
            invoke(other, game, "seek", end, data=run, refused=True)
            invoke(other, game, "fork", door, 2, data=run, refused=True)
            assert invoke(source, game, "record") == run
        results[game] = dict(checked_through=end, first_changed=rows[0], last_changed=rows[-1],
                             changed_field_boundaries=len(rows), changed_facts_at=facts)
    (out / "levels.json").write_text(json.dumps(results, indent=2) + "\n")


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("usage: python3 -IB recording/check_builds.py NEW_DIRECTORY")
    os.environ["BLOOD_OFFLINE"] = "1"
    out = Path(sys.argv[1]).resolve()
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="pond-") as tmp:
        work = Path(tmp)
        for package in PACKAGES:
            target = work / package
            target.mkdir(parents=True, exist_ok=True)
            for source in (ROOT / package).glob("*.blood"):
                (target / source.name).write_bytes(source.read_bytes())
        (work / "workspace.blood").write_text(
            'Workspace { toolchain: "0.0.25", members: ' + json.dumps(PACKAGES) + ' }\n')
        check_levels(work, out)
        inspect = build(ROOT, "inspect.main", work / "inspect")
        first = build(work, "pond.main", work / "first")
        change(work / "recording/pond/game.blood", "priv const BUILD: u32 = 1", "priv const BUILD: u32 = 2")
        change(work / "minimal/game/game.blood", "x: axis(input.left, input.right)",
               "x: if input.left && !input.right { -1 } else { axis(input.left, input.right) }")
        second = build(work, "pond.main", work / "second")
        check(first, second, inspect, out)


if __name__ == "__main__":
    main()
