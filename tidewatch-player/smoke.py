"""Exercise the native SDL event queue and compare the board with Logbook."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

if not __debug__:
    sys.exit("Run without -O to enable smoke assertions")

player, logbook = sys.argv[1:]
dummy = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
dummy.pop("DISPLAY", None)


def run(*args, status=0, data=None, **drivers):
    proc = subprocess.run(args, env=dummy | drivers, input=data, timeout=20, capture_output=True)
    if proc.returncode != status or (status and (proc.stdout or not proc.stderr)):
        raise AssertionError((args, proc.returncode, proc.stderr))
    return proc.stdout


def board(png, source="player"):
    pixels = run(probe, source, data=png)
    assert len(pixels) == 456 * 264 * 4
    return pixels


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    probe = root / "png-probe"
    subprocess.run(["blood", "build", "tidewatch_player.png.main", "--release", "-o", probe],
                   cwd=Path(__file__).resolve().parents[1], env=dummy | {"BLOOD_OFFLINE": "1"},
                   check=True, timeout=180)
    trace = root / "trace.json"
    trace.write_bytes(run(logbook, "demo", "1"))
    expected = json.loads(run(logbook, "inspect", trace, "7"))
    assert expected["state"] == "playing" and expected["collected"] == 0
    assert run(player, "--smoke") == b"Salt Lock | turn 7 | playing | lanterns 0 | audio true\n"
    assert b"--resume" in run(player, "--help", SDL_VIDEODRIVER="missing")
    recorded = root / "with spaces.json"
    recorded.write_bytes(run(player, "--smoke", "--record"))
    # Inspect returns every order, including the selected demo's later turns.
    assert json.loads(run(logbook, "inspect", recorded)) == (expected | {"orders": expected["orders"][:7]})
    assert run(player, "--smoke", SDL_AUDIODRIVER="missing").endswith(b"audio false\n")
    run(player, "--smoke", SDL_VIDEODRIVER="missing", status=1)
    default = board(run(player, "--smoke", "--png"))
    assert default == board(run(logbook, "frame", trace, "7"), "frame")
    assert board(run(player, "--resume", recorded, "--png")) == default
    assert board(run(player, "--resume", trace, "7", "--png")) == default
    assert recorded.read_bytes() == run(logbook, "branch", trace, "7", "")
    for district in range(5):
        voyage = root / f"district-{district}.json"
        original_bytes = run(logbook, "demo", str(district))
        voyage.write_bytes(original_bytes)
        end = len(json.loads(original_bytes)["orders"])
        for turn in (0, 1, end - 1, end):
            image = run(player, "--resume", voyage, str(turn), "--png")
            assert board(image) == board(run(logbook, "frame", voyage, str(turn)), "frame")
        run(player, "--resume", voyage, str(end + 1), "--png", status=1)
        assert voyage.read_bytes() == original_bytes

    # A visibly different player tests actual pack selection, including replay.
    original = root / "original.twap"
    original.write_bytes(run(logbook, "pack"))
    art = root / "art.png"
    art.write_bytes(run(probe, "atlas", data=run(logbook, "atlas", original)))
    pack = root / "custom.twap"
    pack.write_bytes(run(logbook, "set-atlas", original, art))
    before = pack.read_bytes()
    custom = board(run(player, "--smoke", "--pack", pack, "--png"))
    assert custom != default
    assert custom == board(run(logbook, "frame", trace, "7", pack), "frame")
    short = run(logbook, "branch", trace, "7", "")
    trace.write_bytes(short)
    assert board(run(player, "--replay", trace, "--pack", pack, "--png")) == custom
    assert board(run(player, "--resume", trace, "7", "--pack", pack, "--png")) == custom
    assert pack.read_bytes() == before and trace.read_bytes() == short

    assert run(player, "--demo") == b"Gull Haven | turn 22 | arrived | lanterns 3 | audio true\n"
    trace.write_bytes(run(logbook, "branch", trace, "0", "").ljust(4096))
    assert b"turn 0 | playing" in run(player, "--replay", trace)
    run(player, "--png", status=2)
    run(player, "--demo", "--record", status=2)
    run(player, "--resume", trace, "-1", "--png", status=2)
    run(player, "--resume", trace, "18446744073709551616", "--png", status=2)
    run(player, "--resume", trace, "--record", "--png", status=2)
    run(player, "--replay", trace, "--record", status=2)
    run(player, "--demo", "--replay", trace, status=2)
    run(player, "--replay", root, status=1)
    run(player, "--smoke", "--pack", root / "missing", status=1)
    for invalid in (b"\xff", b"{}", b'{"tidewatch":1,"district":0,"orders":"NSS"}',
                    short.ljust(4097)):
        trace.write_bytes(invalid)
        run(player, "--replay", trace, status=1)
        run(player, "--resume", trace, "0", "--png", status=1)
    for invalid in (before[:-1], before + b"x", bytes(324909)):
        pack.write_bytes(invalid)
        run(player, "--smoke", "--pack", pack, status=1)

print("Native keys, recording, resume, replay, Logbook pixels, packs, import failures and SDL fallback passed")
