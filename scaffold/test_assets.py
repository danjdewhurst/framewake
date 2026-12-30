"""Run with python3 -IB scaffold/test_assets.py FRAMEWAKE POST LOGBOOK."""

import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import wave
import zlib


def run(*args, reject=False):
    inputs = {p: p.read_bytes() for p in args if isinstance(p, Path) and p.is_file()}
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            env={**os.environ, "PATH": ""}, timeout=5)
    for path, original in inputs.items():
        if not path.is_file() or path.read_bytes() != original:
            raise AssertionError(f"{args} modified {path}")
    if reject:
        if result.returncode != 1 or result.stdout or not result.stderr.strip():
            raise AssertionError(f"{args} returned {result.returncode}, {len(result.stdout)} bytes")
    elif result.returncode or not result.stdout or result.stderr:
        raise AssertionError(f"{args} returned {result.returncode}: {result.stderr[:500]!r}")
    return result.stdout


def fixture(name, data):
    path = Path(name)
    path.write_bytes(data)
    return path


def tidewatch_report(pack):
    # Logbook has no check command. TWAP v1 stores six counts after the dimensions.
    counts = struct.unpack_from("<6I", pack.read_bytes(), 16)
    return ("TWAP 96x96\n" + "".join(f"{i} {n} samples\n" for i, n in enumerate(counts))).encode()


def exercise(framewake, profile, oracle, other):
    wind = profile == "windpost"
    effects = "jump stamp fall delivery tile".split() if wind else list("012345")
    cli = (framewake, "assets", profile)

    def compare(op, *args):
        if op == "check":
            expected = run(oracle, "check-assets", *args) if wind else tidewatch_report(*args)
        else:
            expected = run(oracle, op, *args)
        actual = run(*cli, op, *args)
        if actual != expected:
            raise AssertionError(f"{profile} {op} {args} differs from reference")
        return actual

    def export(pack):
        compare("check", pack)
        return compare("atlas", pack), [compare("effect", pack, key) for key in effects]

    data = compare("pack")
    pack = fixture("原版 pack", data)
    atlas, clips = export(pack)
    if wind:
        # Same independent 128-frame emitter as the Windpost shell smoke test.
        with wave.open("Emitter-1.wav", "wb") as wav:
            wav.setparams((1, 2, 48000, 128, "NONE", ""))
            wav.writeframes(struct.pack("<hh", 4096, -4096) + bytes(252))
        digest = "6978f7f5efae1f31aff185d22bcfdffbef1aa9683039d12cd4ba8230cd8aaa2d"
        fixture("Manifest.json", json.dumps({
            "schema": 1, "rate": 48000,
            "events": [{"id": "hard tap", "file": "Emitter-1.wav", "frames": 128}],
            "assets": [{"file": "Emitter-1.wav", "bytes": 300, "blake3": digest}] +
                      [{"file": name, "bytes": 1, "blake3": ""} for name in
                       ("Stereo.wav", "Surround.wav", "AmbiX.wav", "Contacts.mid", "Layout.json", "Bloodsynth.tscn")],
        }).encode())
        imported = compare("import-bloodsynth", pack, ".", "jump", "hard tap", "tile", "hard tap")
        if compare("effect", fixture("imported", imported), "tile") != Path("Emitter-1.wav").read_bytes():
            raise AssertionError("Bloodsynth emitter did not round-trip")
        run(*cli, "import-bloodsynth", pack, ".", "jump", "missing", reject=True)
        replacement, _ = export(fixture("dusk", compare("pack", "dusk")))
    else:
        run(*cli, "pack", "dusk", reject=True)
        # Change one pixel in the TWAP atlas and let Logbook encode the PNG.
        changed = bytearray(data)
        changed[40] ^= 1
        struct.pack_into("<I", changed, len(changed) - 4, zlib.crc32(changed[:-4]))
        replacement = run(oracle, "atlas", fixture("variant", changed))

    if replacement == atlas or len(set(clips)) != len(effects):
        raise AssertionError(f"{profile} needs distinct replacement assets")
    png = fixture("夕暮れ.png", replacement)
    edited = fixture("edited", compare("set-atlas", pack, png))
    compare("check", edited)
    # Rotate the original bank so every selector changes its clip and sample count.
    rotated = clips[1:] + clips[:1]
    waves = [fixture(f"音-{i}.wav", clip) for i, clip in enumerate(rotated)]
    for key, wav in zip(effects, waves):
        edited = fixture(f"edited-{key}", compare("set-effect", edited, key, wav))
        compare("check", edited)
    if export(edited) != (replacement, rotated):
        raise AssertionError(f"{profile} edits did not round-trip")

    def reject(*args):
        run(*cli, *args, reject=True)

    wav = waves[0]
    reject()
    reject("unknown")
    reject("pack", "extra")
    reject("check")
    reject("atlas", pack, "extra")
    reject("effect", pack)
    reject("set-atlas", pack)
    reject("set-effect", pack, effects[0])
    for key in (("Jump", "0", "unknown") if wind else ("jump", "-1", "6", "4294967296")):
        reject("effect", pack, key)
        reject("set-effect", pack, key, wav)

    wrong = fixture("other", run(other, "pack"))
    short = fixture("short", data[:-1])
    bad_crc = fixture("bad-crc", data[:-1] + bytes([data[-1] ^ 1]))
    oversized = fixture("oversize-pack", bytes((272680 if wind else 324908) + 1))
    bad_packs = [wrong, short, bad_crc, oversized]
    bad_assets = [fixture("oversize-asset", bytes(1048577))]
    if os.name == "posix":
        pipe = Path(f"{profile}.fifo")
        os.mkfifo(pipe)
        bad_packs.append(pipe)
        bad_assets.append(pipe)
        # A lossy conversion would read the other valid pack.
        compare("check", fixture("invalid-\ufffd", data))
        reject("check", fixture(os.fsdecode(b"invalid-\xff"), data))
    for bad in bad_packs:
        reject("check", bad)
        reject("atlas", bad)
        reject("effect", bad, effects[0])
        reject("set-atlas", bad, png)
        reject("set-effect", bad, effects[0], wav)
    for bad in bad_assets:
        reject("set-atlas", pack, bad)
        reject("set-effect", pack, effects[0], bad)
    reject("set-atlas", pack, wav)
    reject("set-effect", pack, effects[0], png)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    framewake, post, logbook = (str(Path(p).resolve(strict=True)) for p in sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        start = Path.cwd()
        try:
            os.chdir(tmp)
            run(framewake, "assets", reject=True)
            run(framewake, "assets", "unknown", "pack", reject=True)
            exercise(framewake, "windpost", post, logbook)
            exercise(framewake, "tidewatch", logbook, post)
        finally:
            os.chdir(start)
