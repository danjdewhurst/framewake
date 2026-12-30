"""Compare native previews with the independent Python loader and Blood view.so."""
import ctypes
import hashlib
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


# SHA-256 of host.render(view.so, live) after loading each reference pack.
# The collision change in trial does not change the visual edit.
RGBA_SHA256 = {
    "beacon": "62cf2024d72a14d4e169b50f03e7ff4af7f88ba37902f74c9e28ecafabf1e3f2",
    "original": "9f6c1ca5f960a6a8452d87dbe0c01a63fe894f32e9869123767c6c71522389e9",
    "visual": "d18ae202dece5712f54e1f22c59782bef07030e196b4abb45d31227802136dbc",
    "trial": "d18ae202dece5712f54e1f22c59782bef07030e196b4abb45d31227802136dbc",
}

FITTED_BEACON = "981de7611a576bc2bf9f3ed1dc80326e7ad1d7baeb1ae069aac3ea59cbf044cd"


def png_pixels(path):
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
    rows = decoder.decompress(compressed, host.PIXELS * 4 + 449)
    assert decoder.eof and not decoder.unused_data, path
    stride = 1 + 640 * 4
    assert len(rows) == stride * 448 and not any(rows[::stride]), path
    return b"".join(rows[i+1:i+stride] for i in range(0, len(rows), stride))


def check_png(path, pixels):
    assert png_pixels(path) == pixels, path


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


def check_fit(exe, root, work):
    # Move only the visual geometry. The collision box stays at the origin.
    # All draw matrices use 10,000 units per metre. The lighthouse and
    # platform together fit entirely to the right of the fixed picture.
    origin = (root/"beacon.pack").read_bytes()
    data = bytearray(origin)
    for j in range(struct.unpack_from("<i", data, 9*4)[0]):
        offset = (1040 + 14*j)*4
        x, = struct.unpack_from("<i", data, offset)
        struct.pack_into("<i", data, offset, x + 110000)
    source = work/"distant.pack"
    source.write_bytes(data)
    fixed, fitted = work/"outside.png", work/"inside.png"
    run(exe, "preview", source, fixed)
    assert png_pixels(fixed) == bytes.fromhex("101924ff")*host.PIXELS
    run(exe, "preview", "--fit", source, fitted)
    assert hashlib.sha256(png_pixels(fitted)).hexdigest() == FITTED_BEACON
    run(exe, "preview", "--fit", root/"beacon.pack", work/"centred.png")
    assert fitted.read_bytes() == (work/"centred.png").read_bytes()
    run(exe, "preview", "--fit", source, fixed, reject=True)
    assert png_pixels(fixed) == bytes.fromhex("101924ff")*host.PIXELS
    assert source.read_bytes() == data
    source.write_bytes(data[:-4])
    run(exe, "preview", "--fit", source, work/"refused.png", reject=True)
    assert not (work/"refused.png").exists()


def check_kit(root, work):
    # Run without a compiler, a shared library or an executable search path.
    exe = root/"asset-preview"
    for name, digest in RGBA_SHA256.items():
        source, target = root/(name + ".pack"), work/(name + ".png")
        data = source.read_bytes()
        run(exe, "preview", source, target)
        assert hashlib.sha256(png_pixels(target)).hexdigest() == digest, target
        assert source.read_bytes() == data, source
    check_fit(exe, root, work)
    original = root/"original.pack"
    bad_inputs(exe, work, original.read_bytes())
    existing_paths(exe, work, original)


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
        assert hashlib.sha256(expected[stem]).hexdigest() == RGBA_SHA256[stem], stem
        run(exe, "preview", source, target)
        check_png(target, expected[stem])
        assert source.read_bytes() == data
        target.unlink()

    check_fit(exe, out, work)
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
        if len(sys.argv) == 3 and sys.argv[1] == "--kit":
            check_kit(Path(sys.argv[2]), Path(temp))
        else:
            check(Path(sys.argv[1]), Path(temp))
