import json
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def exercise(binary, root):
    def run(*args, reject=False):
        result = subprocess.run([binary, *map(str, args)], cwd=root, timeout=5,
                                capture_output=True, text=True)
        assert (result.returncode > 0 if reject else result.returncode == 0), result
        if reject:
            assert not result.stdout, result
        return result.stderr if reject else result.stdout

    def inspect(path, *boundary):
        return json.loads(run("--inspect", path, *boundary))

    def compare(a, b):
        return json.loads(run("--compare", a, b))

    def explain(a, b):
        report = json.loads(run("--explain", a, b))
        assert report["poses"] == compare(a, b)
        assert report["jumps"] == json.loads(run("--compare-jumps", a, b))
        return report

    assert run() == (
        "Boundary 12 | original lost support | trial grounded\n"
        "Tick 12 | same jump press | only the trial jumped\n"
        "Boundary 20 | original y=55 | trial y=10\n"
        "Undo and redo matched all 21 boundaries\n"
    )
    usage = run("--help")
    assert "--set FILE TICK MASK OUT" in usage and "--truncate FILE BOUNDARY OUT" in usage
    assert "--jump-options FILE TICK" in usage
    assert "--jump FILE TICK" in usage and "--retime FILE FROM TO OUT" in usage
    assert "--compare A B" in usage and "--compare-jumps A B" in usage
    assert "--explain A B" in usage
    original = root / "original.fwmr"
    trial = root / "trial.fwmr"
    buffered = root / "buffered.fwmr"
    run("--record", original)
    data = original.read_bytes()
    magic, version, map_size, ticks = struct.unpack_from("<4sIII", data)
    assert (magic, version, ticks) == (b"FWMR", 1, 20)
    poses = 52 + map_size + ticks
    assert len(data) == poses + 25 * (ticks + 1)
    assert data[52 + map_size:poses] == bytes([2] * 12 + [6] + [2] * 7)

    end = inspect(original)
    assert end["ticks"] == end["boundary"] == 20 and end["next"] is None
    assert end["position"]["y"] == 55 and end["grounded"] is False
    assert end["terrain"] == {
        "columns": 10, "rows": 3, "cell": {"x": 8, "y": 8},
        "origin": {"x": 0, "y": 0}, "frames": 1,
    }
    step = inspect(original, 11)["next"]
    assert step["tick"] == 11 and step["support"] == "ground" and step["walked_off"] is True
    edge = inspect(original, 12)
    assert edge["boundary"] == 12 and edge["grounded"] is False and edge["grace"] == 0
    press = edge["next"]
    assert press["input"] == {"left": False, "right": True, "jump": True}
    assert press["support"] == "unsupported" and press["jump"] == "none"
    assert inspect(original, 13)["jumped"] is False
    assert json.loads(run("--jump", original, 12)) == {
        "tick": 12, "played_ticks": 20, "support": "unsupported",
        "walked_off_tick": 11, "first_unsupported_tick": 12,
        "result": "expired", "resolved_tick": 12,
        "landing": "not_applicable", "landing_boundary": None,
    }
    options = json.loads(run("--jump-options", original, 12))
    assert options == {
        "earlier": {"press_tick": 11, "launch_tick": 11, "source": "press"},
        "later": None,
    }
    assert original.read_bytes() == data
    for invalid in (11, 20, -1, "NaN", 2**64 - 1, 2**64):
        run("--jump-options", original, invalid, reject=True)
        run("--jump", original, invalid, reject=True)
    run("--jump", original, reject=True)
    run("--jump", original, 12, "extra", reject=True)

    run("--retry", original, "grace", 1, trial)
    saved = inspect(trial, 12)
    assert saved["position"] == edge["position"] and saved["position"]["x"] == 32
    assert saved["rules"]["grace"] == saved["grace"] == 1
    assert saved["next"]["input"] == press["input"]
    assert saved["next"]["support"] == "grace" and saved["next"]["jump"] == "press"
    assert inspect(trial, 13)["jumped"] is True
    assert saved["next"]["resolved"] == {"x": 2, "y": -3}
    assert inspect(trial)["position"]["y"] == 10 and inspect(trial)["grounded"]
    assert json.loads(run("--jump", trial, 12)) == {
        "tick": 12, "played_ticks": 20, "support": "grace",
        "walked_off_tick": 11, "first_unsupported_tick": None,
        "result": "press", "resolved_tick": 12,
        "landing": "landed", "landing_boundary": 19,
    }
    report = compare(original, trial)
    assert report["common_through"] == 20 and report["unmatched_a"] == report["unmatched_b"] == 0
    assert report["differences"] == {"first": 12, "last": 20, "field": "grace", "count": 9}
    assert json.loads(run("--compare-jumps", original, trial)) == {
        "compared_ticks": 20, "unmatched_a": 0, "unmatched_b": 0,
        "first_difference": {"tick": 12, "a": "none", "b": "press"},
        "last_difference": 12, "different_ticks": 1,
    }
    effects = explain(original, trial)
    assert effects["authored"] == {
        "rules": [{"rule": "grace", "original": 0, "trial": 1}],
        "terrain_changed": False, "spawn_changed": False, "size_changed": False,
        "ticks_a": 20, "ticks_b": 20, "first_input": None, "changed_inputs": 0,
    }
    assert effects["first_position_boundary"] == 13
    assert effects["first_landing"] == {"boundary": 19, "a": False, "b": True}
    assert effects["rejoined_from"] is None

    # Truncation masks the jump, motion and landing, but not the grace change.
    partial = root / "through-12.fwmr"
    run("--truncate", trial, 12, partial)
    effects = explain(original, partial)
    assert effects["authored"]["ticks_b"] == 12
    assert effects["poses"]["unmatched_a"] == 8
    assert effects["poses"]["differences"]["first"] == 12
    assert effects["jumps"]["first_difference"] is None
    assert effects["first_position_boundary"] is effects["first_landing"] is effects["rejoined_from"] is None

    # An expired press changes no pose. One extra buffer tick changes only the controller.
    no_press = root / "no-press.fwmr"
    run("--set", original, 12, 2, no_press)
    effects = explain(original, no_press)
    assert effects["authored"]["first_input"] == {"tick": 12, "a": 6, "b": 2}
    assert effects["authored"]["changed_inputs"] == 1 and not effects["authored"]["rules"]
    assert effects["poses"]["differences"] is effects["rejoined_from"] is None
    brief = root / "brief.fwmr"
    run("--retry", original, "buffer", 1, brief)
    effects = explain(original, brief)
    assert effects["poses"]["differences"] == {"first": 13, "last": 13, "field": "pending", "count": 1}
    assert effects["rejoined_from"] == 14 and effects["first_position_boundary"] is None

    restored = root / "restored.fwmr"
    run("--retry", trial, "grace", 0, restored)
    assert restored.read_bytes() == data
    report = compare(original, restored)
    assert report["common_through"] == 20 and report["differences"] is None

    run("--retry", original, "buffer", 4294967295, buffered)
    assert explain(original, buffered)["authored"]["rules"] == [
        {"rule": "buffer", "original": 0, "trial": 4294967295},
    ]
    waiting = inspect(buffered, 13)
    assert waiting["rules"]["buffer"] == waiting["pending"] == 4294967295
    assert waiting["jumped"] is False
    pending = json.loads(run("--jump", buffered, 12))
    assert pending["result"] == pending["landing"] == "unknown"
    assert pending["resolved_tick"] is pending["landing_boundary"] is None
    shorter = root / "short.fwmr"
    prefix = bytearray(data[:poses - 1] + data[poses:-25])
    struct.pack_into("<I", prefix, 12, ticks - 1)
    shorter.write_bytes(prefix)
    report = compare(original, shorter)
    assert report["common_through"] == 19 and report["differences"] is None
    assert report["unmatched_a"] == 1 and report["unmatched_b"] == 0
    assert json.loads(run("--compare-jumps", shorter, original)) == {
        "compared_ticks": 19, "unmatched_a": 0, "unmatched_b": 1,
        "first_difference": None, "last_difference": None, "different_ticks": 0,
    }
    empty = root / "empty.fwmr"
    spawn = bytearray(data[:poses - ticks] + data[poses:poses + 25])
    struct.pack_into("<I", spawn, 12, 0)
    empty.write_bytes(spawn)
    assert explain(empty, original)["poses"]["common_through"] == 0
    # A decorative tile edit changes the map even if no pose differs.
    altered = bytearray(spawn)
    struct.pack_into("<H", altered, 52 + 36, 1)
    painted = root / "painted.fwmr"
    painted.write_bytes(altered)
    effects = explain(empty, painted)
    assert effects["authored"]["terrain_changed"] and effects["poses"]["differences"] is None
    # Change both the recorded spawn and its reference pose on the same floor.
    struct.pack_into("<iii", altered, 16, 10, 10, 5)
    struct.pack_into("<i", altered, 52 + map_size, 10)
    shifted = root / "shifted.fwmr"
    shifted.write_bytes(altered)
    effects = explain(painted, shifted)
    assert effects["authored"]["spawn_changed"] and effects["authored"]["size_changed"]
    assert effects["first_position_boundary"] == 0 and effects["first_landing"] is None
    assert json.loads(run("--compare-jumps", original, empty)) == {
        "compared_ticks": 0, "unmatched_a": 20, "unmatched_b": 0,
        "first_difference": None, "last_difference": None, "different_ticks": 0,
    }

    # Waiting one tick keeps the same jump press on the platform.
    paused = root / "wait here.fwmr"
    run("--set", original, 11, 0, paused)
    assert inspect(paused, 12)["next"]["input"] == press["input"]
    assert json.loads(run("--jump", paused, 12))["landing_boundary"] == 20
    assert compare(original, paused)["differences"]["first"] == 12
    resumed = root / "resumed.fwmr"
    run("--set", paused, 11, 2, resumed)
    assert resumed.read_bytes() == data

    cut = root / "cut.fwmr"
    run("--truncate", original, 19, cut)
    assert cut.read_bytes() == prefix
    continued = root / "continued.fwmr"
    run("--set", cut, 19, 2, continued)
    assert continued.read_bytes() == data
    start = root / "spawn.fwmr"
    run("--truncate", original, 0, start)
    assert start.read_bytes() == spawn
    for mask in range(8):
        first = root / f"tick-{mask}.fwmr"
        run("--set", start, 0, mask, first)
        assert inspect(first)["ticks"] == 1
        assert inspect(first, 0)["next"]["input"] == {
            "left": bool(mask & 1), "right": bool(mask & 2), "jump": bool(mask & 4),
        }

    moved = root / "jump moved.fwmr"
    run("--retime", original, 12, 11, moved)
    edited = moved.read_bytes()
    assert edited[:52 + map_size] == data[:52 + map_size]
    assert edited[52 + map_size:poses] == bytes([2] * 11 + [6] + [2] * 8)
    assert edited[poses:poses + 12 * 25] == data[poses:poses + 12 * 25]
    assert compare(original, moved)["differences"]["first"] == 12
    assert json.loads(run("--jump", moved, 11))["result"] == "press"
    run("--jump", moved, 12, reject=True)
    run("--jump-options", moved, 11, reject=True)
    undone = root / "undone.fwmr"
    run("--retime", moved, 11, 12, undone)
    assert undone.read_bytes() == original.read_bytes() == data

    bad = root / "bad.fwmr"
    output = root / "unused.fwmr"
    altered = bytearray(data)
    altered[poses + 12 * 25] ^= 1
    bad.write_bytes(altered)
    error = run("--inspect", bad, 0, reject=True)
    assert "boundary 12" in error and "position.x" in error, error
    assert "boundary 12" in run("--jump-options", bad, 12, reject=True)
    assert "boundary 12" in run("--jump", bad, 12, reject=True)
    run("--compare", original, bad, reject=True)
    run("--explain", original, bad, reject=True)
    run("--explain", bad, trial, reject=True)
    run("--explain", original, reject=True)
    run("--compare-jumps", original, bad, reject=True)
    run("--compare-jumps", bad, trial, reject=True)
    run("--compare-jumps", original, reject=True)
    run("--retry", bad, "grace", 1, output, reject=True)
    run("--retime", bad, 12, 11, output, reject=True)
    for command in (("--set", bad, 11, 0), ("--truncate", bad, 0),
                    ("--set", original, 0), ("--truncate", original, 0, 1)):
        run(*command, output, reject=True)
    for invalid in (-1, "right", 8, 255, 2**64):
        run("--set", original, 0, invalid, output, reject=True)
    for invalid in (-1, "end", 21, 2**64):
        run("--set", original, invalid, 1, output, reject=True)
        run("--truncate", original, invalid, output, reject=True)
    assert not output.exists()
    run("--set", original, 0, 0, original, reject=True)
    run("--truncate", original, 0, original, reject=True)
    for src, dest in [(11, 13), (12, 12), (12, 20), (20, 0), (-1, 0), (12, "no"), (12, 2**64)]:
        run("--retime", original, src, dest, output, reject=True)
        assert not output.exists()
    run("--retime", original, 12, 11, original, reject=True)
    altered[poses + ticks * 25 + 24] = 16
    bad.write_bytes(altered)
    assert "Invalid" in run("--inspect", bad, reject=True)
    with bad.open("wb") as oversized:
        oversized.truncate(1_132_722)
    assert "1132721 bytes" in run("--jump", bad, 12, reject=True)
    bad.write_bytes(data[:-1])
    run("--inspect", bad, reject=True)
    for invalid in ("NaN", -1, 21):
        run("--inspect", original, invalid, reject=True)
    run("--inspect", root, reject=True)
    run("--record", output, "extra", reject=True)
    run("--retry", "missing", "grace", 1, output, reject=True)
    for rule, value in [("speed", 1), ("buffer", -1), ("grace", 4294967296)]:
        run("--retry", original, rule, value, output, reject=True)
    assert not output.exists()

    link = root / "link"
    link.symlink_to(output)
    run("--retry", original, "grace", 1, link, reject=True)
    run("--retime", original, 12, 11, link, reject=True)
    run("--set", original, 0, 0, link, reject=True)
    run("--truncate", original, 0, link, reject=True)
    assert link.is_symlink() and not output.exists()
    run("--retry", original, "grace", 1, original, reject=True)
    run("--record", bad, reject=True)
    assert bad.read_bytes() == data[:-1] and original.read_bytes() == data


if __name__ == "__main__":
    binary, = sys.argv[1:]
    with TemporaryDirectory() as directory:
        exercise(Path(binary).resolve(), Path(directory))
