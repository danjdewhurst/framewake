"""Compare native previews with the independent Python loader and Blood view.so."""
import ctypes
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

import host

if not __debug__:
    sys.exit("preview checks require Python assertions")


def check_png(path, pixels):
    # Check unfiltered RGBA8 scanlines, independent of compression and IDAT splits.
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n"), path
    at = 8
    compressed = bytearray()
    while True:
        size, tag = struct.unpack_from(">I4s", data, at)
        end = at + 8 + size
        payload = data[at+8:end]
        assert zlib.crc32(tag + payload) == struct.unpack_from(">I", data, end)[0], path
        if at == 8:
            assert tag == b"IHDR" and payload == struct.pack(">IIBBBBB", 640, 448, 8, 6, 0, 0, 0), path
        elif tag == b"IEND":
            assert not payload and end + 4 == len(data), path
            break
        else:
            assert tag == b"IDAT", path
            compressed.extend(payload)
        at = end + 4
    decoder = zlib.decompressobj()
    rows = decoder.decompress(compressed, len(pixels) + 449)
    assert decoder.eof and not decoder.unused_data, path
    assert rows == b"".join(b"\0" + pixels[i:i+2560] for i in range(0, len(pixels), 2560)), path


def run(exe, *args, reject=False):
    result = subprocess.run([exe, *args], capture_output=True, timeout=10, umask=0o022)
    assert result.returncode == int(reject), (args, result)
    if reject:
        assert result.stderr, args


def bad_inputs(exe, work, data):
    source, target = work/"bad.pack", work/"bad.png"
    fifo = work/"pipe"
    os.mkfifo(fifo)
    for path in (source, work, fifo):
        run(exe, "preview", path, target, reject=True)
        assert not target.exists(), path
    short = data[:4] + struct.pack("<I", len(data)//4 - 1) + data[8:-4]
    for raw in (short, b"", b"FWA1", b"1AWF" + data[4:], data[:-1], data[:-4],
                data + b"x", data + bytes(4), data.ljust(4*host.WORDS + 1, b"\0"),
                data[:4] + struct.pack("<i", -1) + data[8:]):
        source.write_bytes(raw)
        run(exe, "preview", source, target, reject=True)
        assert not target.exists() and source.read_bytes() == raw, len(raw)


def existing_paths(exe, work, source):
    data = source.read_bytes()
    artist, hard, link, dangling = (work/name for name in ("artist.png", "hard", "link", "dangling"))
    artist.write_bytes(b"keep")
    hard.hardlink_to(source)
    link.symlink_to(source)
    dangling.symlink_to(work/"missing")
    for target in (artist, source, hard, link, dangling, work, "", str(work/"new")+"/"):
        run(exe, "preview", source, target, reject=True)
        assert source.read_bytes() == data and artist.read_bytes() == b"keep", target
        assert hard.samefile(source) and link.readlink() == source
        assert dangling.readlink() == work/"missing" and not dangling.exists()
        assert not (work/"new").exists() and not list(work.glob(".preview-*"))


def check(out, work):
    exe, lib = out/"preview", host.load(out)
    expected = {}
    for stem in ("original", "visual", "beacon", "trial"):
        source, target = work/(stem + ".pack"), work/(stem + ".png")
        data = (out/source.name).read_bytes()
        source.write_bytes(data)
        live = (ctypes.c_int32 * host.WORDS)()
        host.replace(lib, live, host.pack(source))
        expected[stem] = host.render(lib, live)
        run(exe, "preview", source, target)
        check_png(target, expected[stem])
        assert source.read_bytes() == data
        target.unlink()

    original, visual = work/"original.pack", work/"visual.pack"
    bad_inputs(exe, work, original.read_bytes())
    existing_paths(exe, work, original)
    for args in [(), ("offline", ""), ("offline", original), ("preview", "", work/"bad.png"),
                 ("preview", str(original)+"/", work/"bad.png"), ("preview", original)]:
        run(exe, *args, reject=True)
    assert not (work/"bad.png").exists()

    named = work/"quai 🛶.png"
    run(exe, "preview", original, named)
    check_png(named, expected["original"])
    named.unlink()

    # The compatibility command must select the tool from the requested build.
    script = Path(__file__).with_name("host.py")
    run(sys.executable, "-EB", script, "preview", "", original, named, reject=True)
    run(sys.executable, "-EB", script, "preview", out/"missing"/"..", original, named, reject=True)
    run(sys.executable, "-EB", script, "preview", out, original, named)
    check_png(named, expected["original"])

    first, second = work/"original.png", work/"visual.png"
    second.symlink_to(original)
    run(exe, "offline", work, reject=True)
    assert second.readlink() == original and original.read_bytes() == (out/"original.pack").read_bytes()
    second.unlink()
    first.unlink()

    for rerun in (False, True):
        if rerun:
            for stem in ("original", "visual"):
                (work/(stem + ".png")).write_bytes(b"stale")
        run(exe, "offline", work)
        for stem in ("original", "visual"):
            target = work/(stem + ".png")
            check_png(target, expected[stem])

    first.write_bytes(b"locked")
    first.chmod(0o444)
    second.write_bytes(b"unfinished")
    run(exe, "offline", work, reject=True)
    assert first.read_bytes() == b"locked" and second.read_bytes() == b"unfinished"
    assert first.stat().st_mode & 0o777 == 0o444
    first.chmod(0o600)
    second.chmod(0o660)
    run(exe, "offline", work)
    assert first.stat().st_mode & 0o777 == 0o600
    assert second.stat().st_mode & 0o777 == 0o660
    check_png(first, expected["original"])
    check_png(second, expected["visual"])

    (work/"preview").symlink_to(exe.absolute())
    run(sys.executable, "-EB", script, "offline", work)
    check_png(second, expected["visual"])

    # Both candidates are valid in isolation. Only replacement must fail.
    changed = host.pack(visual)
    changed[1035] += 1  # First object ID, still below the second.
    assert lib.asset_validate(changed, len(changed)) == 0
    for candidate in (bytes(changed), (work/"trial.pack").read_bytes()):
        visual.write_bytes(candidate)
        for stale in (False, True):
            first.write_bytes(b"stale original")
            if stale:
                second.write_bytes(b"keep this preview")
            else:
                second.unlink()
            run(exe, "offline", work, reject=True)
            # The pair publishes one PNG at a time. The first update stands.
            check_png(first, expected["original"])
            assert visual.read_bytes() == candidate
            if stale:
                assert second.read_bytes() == b"keep this preview"
            else:
                assert not second.exists()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(Path(sys.argv[1]), Path(temp))
