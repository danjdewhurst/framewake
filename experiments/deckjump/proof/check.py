"""Check the public tools and retain native files for the Wasm comparison."""

import ctypes as ct
from pathlib import Path
from struct import pack, unpack_from
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from zlib import crc32

if not __debug__:
    raise SystemExit("Verification requires assertions.")


def command(tool, *args, reject=False):
    files = {p: p.read_bytes() for p in args if isinstance(p, Path) and p.is_file()}
    result = run([root / tool, *args], capture_output=True, timeout=10)
    for path, before in files.items():
        assert path.read_bytes() == before, path
    if reject:
        assert result.returncode == 1 and result.stderr and not result.stdout, args
    else:
        result.check_returncode()
        assert not result.stderr and result.stdout, args
    return result.stdout


def deck(*args, **kw):
    return command("deckcli", *args, **kw)


def yard(*args, **kw):
    return command("yardcli", *args, **kw)


def verify_native():
    lib = ct.CDLL(str(root / "jump.so"))
    verify = lib.jump_verify
    verify.argtypes = [ct.POINTER(ct.c_int32), ct.c_size_t] * 2 + [ct.c_char_p, ct.c_size_t] * 2 + [ct.c_uint32]
    verify.restype = ct.c_uint32

    def words(data):
        return (ct.c_int32 * (len(data) // 4)).from_buffer_copy(data)

    original = words(start.read_bytes())
    for name, last in (("original", 180), ("visual", 180), ("trial", 98), ("moved", 180)):
        pack_name = "trial" if name == "moved" else name
        revision = words(b"" if name == "original" else (root / f"{pack_name}.pack").read_bytes())
        scene = (root / f"{name}.gscn").read_bytes()
        evidence = (root / f"{name}.gobs").read_bytes()
        assert verify(original, len(original), revision, len(revision),
                      scene, len(scene), evidence, len(evidence), name == "moved") == last, name
        assert not lib.blood_last_trap_code()


def record():
    # The visual-only revision cannot change any recording or observation
    # byte. The raised deck differs from it only in its two collision heights.
    a, b, c = (p.read_bytes() for p in (start, visual, raised))
    assert a[:36] == b[:36] and a[36:] != b[36:]
    assert b[:16] == c[:16] and b[20:28] == c[20:28] and b[32:] == c[32:]
    for name, path in (("original", start), ("visual", visual), ("trial", raised)):
        data = deck("--record", path) if path == start else deck("--revise", source, path)
        file = root / f"{name}.gscn"
        file.write_bytes(data)
        assert data[:4] == b"GSCN" and crc32(data[:-4]) == unpack_from("<I", data, len(data)-4)[0]
        assert unpack_from("<III", data, 16) == (180, 3, 25)
        assert data[28:208] == bytes([17]) + bytes([1])*59 + bytes(120)
        # The last spawn holds the static box. Check both authored corners.
        box = list(unpack_from("<6i", path.read_bytes(), 12))
        box[0] += 304200
        box[3] += 304200
        assert unpack_from("<7I6i", data, len(data)-68) == (0, 1, 90, 0, 0, 1, 0xffffffff, *box)
        evidence = yard("--observe", file)
        (root / f"{name}.gobs").write_bytes(evidence)
        if path == visual:
            assert data == source.read_bytes()
            assert evidence == (root / "original.gobs").read_bytes()
    assert deck("--revise", trial, start) == source.read_bytes()
    assert b"Compared boundaries 0 through 180." in deck("--explain", source, visual)
    assert b"Contacts matched. Blocked motion matched." in deck("--explain", source, visual)
    report = deck("--explain", source, raised)
    for line in (b"Compared boundaries 0 through 98.", b"original=82, revision=0.",
                 b"Collider 90 first changed at boundary 1.", b"Courier first changed at boundary 59.",
                 b"Contacts first changed at boundary 59. Blocked motion first changed at boundary 59.",
                 b"Input 58 (controls=1)", b"Collider 90 limited X movement from 2700 to 1200.",
                 b"Revision fell at boundary 98"):
        assert report.count(line) == 1, report
    summary = yard("--compare", source, trial)
    assert b"Courier differences=40, first=59, last=98." in summary
    assert b"Trace differences=40, first=59, last=98." in summary
    assert b"Colliders differences=98, first=1, last=98, first ID=90." in summary
    assert b"y=90/0" in yard("--inspect", source, "60")
    assert b"x=0/90" in yard("--inspect", trial, "59")
    yard("--inspect", trial, "99", reject=True)

    yard("--move-jump", trial, "1", "2", reject=True)
    moved = root / "moved.gscn"
    data = yard("--move-jump", trial, "0", "1")
    # Only the two press bits and the CRC may change. Include the unused
    # controls after the fall, the grace rule and every collider edit.
    expected = bytearray(trial.read_bytes()[:-4])
    expected[28] ^= 16
    expected[29] ^= 16
    assert data == expected + pack("<I", crc32(expected))
    moved.write_bytes(data)
    (root / "moved.gobs").write_bytes(yard("--observe", moved))
    assert b"y=90/0" in yard("--inspect", moved, "59")
    assert b"Start support=90 " in yard("--inspect", moved, "180")


def cases(tmp):
    altered = tmp / "candidate.pack"
    data = start.read_bytes()
    # At one unit below the original top the courier misses by one unit,
    # then lands on the next tick. Raising instead keeps the same contact.
    for y, expected in [(-1, b"Contacts first changed at boundary 60. Blocked motion first changed at boundary 61."),
                        (1, b"Contacts matched. Blocked motion first changed at boundary 60.")]:
        altered.write_bytes(data[:28] + pack("<i", y) + data[32:])
        assert expected in deck("--explain", source, altered)
    for bad in (b"", data[:-1], data[:-4], data + bytes(4), bytes(47037*4+4),
                data[:8] + pack("<i", 1) + data[12:], data[:-4] + bytes([255])*4,
                data[:12] + pack("<i", -250000) + data[16:],
                data[:24] + pack("<i", 1800001) + data[28:]):
        altered.write_bytes(bad)
        deck("--record", altered, reject=True)
        deck("--revise", source, altered, reject=True)
        deck("--explain", source, altered, reject=True)
    deck("--record", tmp, reject=True)
    deck("--record", tmp / "missing", reject=True)
    deck("--revise", source, root / "beacon.pack", reject=True)
    deck("--revise", root / "original.gobs", raised, reject=True)
    deck("--record", reject=True)
    deck("--revise", source, raised, "extra", reject=True)
    saved = tmp / "original.gscn"
    saved.write_bytes(source.read_bytes()[:-1])
    deck("--revise", saved, raised, reject=True)
    saved.write_bytes(yard("--record-scene", "12", "3"))
    deck("--revise", saved, raised, reject=True)
    saved.write_bytes(yard("--retry", source, "4"))
    assert deck("--revise", saved, raised) == yard("--retry", trial, "4")


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    start, visual, raised = (root / f"{name}.pack" for name in ("original", "visual", "trial"))
    source = root / "original.gscn"
    trial = root / "trial.gscn"
    record()
    with TemporaryDirectory() as temp:
        cases(Path(temp))
    verify_native()
    print("Verified GSCN, GOBS, contact changes, blocked moves and native seeks.")
