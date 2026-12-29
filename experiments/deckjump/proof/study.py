"""Build FJMP v1 independently from the public recording and observation tools."""

from pathlib import Path
from struct import pack, unpack_from
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from zlib import crc32

if not __debug__:
    raise SystemExit("Verification requires assertions.")

ROLES = ("original", "revision", "later")
CAMERA = (1.92, 0.18, 1.12)


def command(*args, tool="deckcli", reject=False):
    inputs = {p: p.read_bytes() for p in args if isinstance(p, Path) and p.is_file()}
    result = run([root / tool, *args], cwd=tmp, capture_output=True, timeout=10)
    for path, before in inputs.items():
        assert path.read_bytes() == before, path
    if reject:
        assert result.returncode == 1 and result.stderr and not result.stdout, args
    else:
        result.check_returncode()
        assert result.stdout and not result.stderr, args
    return result.stdout


def seal(body):
    return body + pack("<I", crc32(body))


def encode(blocks, count, at, undo=0, flags=0, camera=CAMERA):
    header = pack("<4s5I3f", b"FJMP", 1, count, at, undo, flags, *camera)
    return seal(header + b"".join(pack("<I", len(b)) + b for b in blocks))


def inspect(path, mode, at, undo=0, flags=0):
    line = f"FJMP 1, mode={mode}, boundary={at}, undo={undo}, flags={flags}."
    assert command("--inspect-study", path).splitlines()[0] == line.encode(), line


def check(at, original, revision=None, later=False):
    packs = [original] + ([revision] if revision else [])
    scenes = [command("--record", original)]
    source = tmp / "source.gscn"
    source.write_bytes(scenes[0])
    if revision:
        scenes.append(command("--revise", source, revision))
    if later:
        source.write_bytes(scenes[1])
        scenes.append(command("--move-jump", source, "0", "1", tool="yardcli"))
    captures = []
    for scene in scenes:
        source.write_bytes(scene)
        captures.append(command("--observe", source, tool="yardcli"))

    count = len(scenes)
    undo = at if later else 0
    blocks = [p.read_bytes() for p in packs] + captures
    study = tmp / "saved.fjmp"
    data = command("--study", str(at), *packs, *(["--later"] if later else []))
    assert data == encode(blocks, count, at, undo), (at, packs, later)
    study.write_bytes(data)
    inspect(study, ("solo", "pair", "timing")[count-1], at, undo)
    for i, role in enumerate(ROLES[:count]):
        expected = (blocks[min(i, 1)], scenes[i], captures[i])
        for kind, artifact in zip(("pack", "gscn", "gobs"), expected):
            assert command("--extract", study, role, kind) == artifact, (role, kind)
    for role in ROLES[count:]:
        command("--extract", study, role, "pack", reject=True)
    return blocks


def corruptions(blocks):
    path = tmp / "bad.fjmp"

    def reject(data, reason):
        path.write_bytes(data)
        for args in [("--inspect-study", path), ("--extract", path, "original", "pack")]:
            try:
                command(*args, reject=True)
            except AssertionError as error:
                raise AssertionError(reason) from error

    good = encode(blocks, 3, 59, 59)
    for data in (b"", good[:-1], good + b"x", bytes(2**21 + 1)):
        reject(data, ("size", len(data)))
    body = good[:-4]
    reject(body + pack("<I", crc32(body) ^ 1), "CRC")
    reject(seal(body[:-1]), "short final block")
    reject(seal(body + b"x"), "trailing payload")
    for offset, values in [(0, [0]), (4, [2]), (8, [0, 2, 4]), (12, [181]), (16, [181]),
                           (20, [8]), (36, [0, len(blocks[0])+1, 0xffffffff])]:
        for value in values:
            reject(seal(body[:offset] + pack("<I", value) + body[offset+4:]), (offset, value))
    for camera in [(float("nan"), .18, 1), (1, float("inf"), 1), (1, 0, 0), (1, 0, 5)]:
        reject(encode(blocks, 3, 59, 59, camera=camera), camera)
    reject(encode(blocks[:-1], 2, 59, 1), "inactive undo")

    # Each substitute is valid on its own. Check the binding to its role and deck.
    for i, replacement in [(1, blocks[0]), (2, blocks[3]), (3, blocks[4]), (4, blocks[3])]:
        reject(encode(blocks[:i] + [replacement] + blocks[i+1:], 3, 59, 59), ("block", i))
    # Keep the recipe and both CRCs valid, but change a recorded state word.
    capture = bytearray(blocks[-1][:-4])
    first_mask = 16 + unpack_from("<I", capture, 8)[0]
    assert unpack_from("<I", capture, first_mask)[0]
    capture[first_mask+4] ^= 2
    reject(encode(blocks[:-1] + [seal(capture)], 3, 59, 59), "altered observation")


def verify():
    original, visual, trial, beacon = (root / f"{name}.pack" for name in
                                       ("original", "visual", "trial", "beacon"))
    custom = tmp / "custom.pack"
    art = visual.read_bytes()
    custom.write_bytes(art[:28] + pack("<i", 1) + art[32:])
    check(0, custom)
    solo = check(98, trial)
    invalid = tmp / "past-end.fjmp"
    invalid.write_bytes(encode(solo, 1, 99))
    command("--inspect-study", invalid, reject=True)
    check(180, original, visual)
    check(180, original, trial)  # Only the original still has observations.
    blocks = check(59, original, trial, later=True)
    corruptions(blocks)

    # The active timing pair reaches 180. The saved pair only reaches 98.
    short = check(98, trial, trial, later=True)
    tail = command("--study", "180", trial, trial, "--later", "98")
    assert tail == encode(short, 3, 180, 98)
    for undo in ("99", "181", "-1", "abc", ""):
        command("--study", "180", trial, trial, "--later", undo, reject=True)
    saved = tmp / "tail.fjmp"
    saved.write_bytes(encode(short, 3, 180, 98, 7, (-1, .5, 2)))
    inspect(saved, "timing", 180, 98, 7)
    assert command("--extract", saved, "later", "gobs") == short[-1]
    saved.write_bytes(encode(short, 3, 180, 99))
    command("--inspect-study", saved, reject=True)

    for args in [(), ("-1", original), ("x", original), ("181", original), ("99", trial),
                 ("99", trial, trial, "--later"), ("59", original, beacon),
                 ("0", original, trial, "--bad"), ("0", tmp), ("0", invalid), ("0", tmp / "missing")]:
        command("--study", *args, reject=True)
    valid = tmp / "saved.fjmp"
    for args in [("--inspect-study",), ("--inspect-study", valid, "extra"),
                 ("--inspect-study", tmp), ("--extract", valid, "original"),
                 ("--extract", valid, "unknown", "pack"), ("--extract", valid, "later", "fjmp")]:
        command(*args, reject=True)
    inspect(valid, "timing", 98, 98)


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        verify()
    print("Verified FJMP bytes, selections, extraction and rejection of invalid studies.")
