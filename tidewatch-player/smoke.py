"""Exercise the native SDL event queue and compare the board with Logbook."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image


if not __debug__:
    sys.exit("Run without -O to enable smoke assertions")

player, logbook = sys.argv[1:]
dummy = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
dummy.pop("DISPLAY", None)


def run(*args, status=0, **drivers):
    proc = subprocess.run(args, env=dummy | drivers, timeout=20, capture_output=True)
    if proc.returncode != status or (status and (proc.stdout or not proc.stderr)):
        raise AssertionError((args, proc.returncode, proc.stderr))
    return proc.stdout


def board(png):
    image = Image.open(io.BytesIO(png))
    assert image.size == (456, 312)
    return image.crop((0, 28, 456, 292)).tobytes()


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    trace = root / "trace.json"
    trace.write_bytes(run(logbook, "demo", "1"))
    expected = json.loads(run(logbook, "inspect", trace, "7"))
    assert expected["state"] == "playing" and expected["collected"] == 0
    assert run(player, "--smoke") == b"Salt Lock | turn 7 | playing | lanterns 0 | audio true\n"
    assert run(player, "--smoke", SDL_AUDIODRIVER="missing").endswith(b"audio false\n")
    run(player, "--smoke", SDL_VIDEODRIVER="missing", status=1)
    default = board(run(player, "--smoke", "--png"))
    assert default == Image.open(io.BytesIO(run(logbook, "frame", trace, "7"))).tobytes()

    # A visibly different player tests actual pack selection, including replay.
    original = root / "original.twap"
    original.write_bytes(run(logbook, "pack"))
    atlas = Image.open(io.BytesIO(run(logbook, "atlas", original)))
    atlas.paste((240, 100, 255, 255), (0, 0, 96, 24))
    art = root / "art.png"
    atlas.save(art)
    pack = root / "custom.twap"
    pack.write_bytes(run(logbook, "set-atlas", original, art))
    before = pack.read_bytes()
    custom = board(run(player, "--smoke", "--pack", pack, "--png"))
    assert custom != default
    assert custom == Image.open(io.BytesIO(run(logbook, "frame", trace, "7", pack))).tobytes()
    short = run(logbook, "branch", trace, "7", "")
    trace.write_bytes(short)
    assert board(run(player, "--replay", trace, "--pack", pack, "--png")) == custom
    assert pack.read_bytes() == before and trace.read_bytes() == short

    assert run(player, "--demo") == b"Gull Haven | turn 22 | arrived | lanterns 3 | audio true\n"
    trace.write_bytes(run(logbook, "branch", trace, "0", "").ljust(4096))
    assert b"turn 0 | playing" in run(player, "--replay", trace)
    run(player, "--png", status=2)
    run(player, "--demo", "--replay", trace, status=2)
    run(player, "--replay", root, status=1)
    run(player, "--smoke", "--pack", root / "missing", status=1)
    for invalid in (b"\xff", b"{}", b'{"tidewatch":1,"district":0,"orders":"NSS"}',
                    short.ljust(4097)):
        trace.write_bytes(invalid)
        run(player, "--replay", trace, status=1)
    for invalid in (before[:-1], before + b"x", bytes(324909)):
        pack.write_bytes(invalid)
        run(player, "--smoke", "--pack", pack, status=1)

print("Native keys, replay, Logbook pixels, packs, import failures and SDL fallback passed")
