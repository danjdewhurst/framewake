"""Black-box checks for historical comparisons. Run with the --check bin directory."""

import subprocess
import sys
from pathlib import Path
from struct import pack, unpack_from
from tempfile import TemporaryDirectory
from zlib import crc32


def seal(body):
    return body + pack("<I", crc32(body))


def replace_word(data, offset, value):
    return seal(data[:offset] + pack("<I", value) + data[offset + 4:-4])


def last_mask(data, source, end):
    if source.startswith(b"GTRY"):
        # The same controls with an empty edit list.
        source = seal(b"GSCN" + source[4:24] + bytes(4) + source[24:-4])
    assert unpack_from("<4sIII", data) == (b"GOBS", 1, len(source), end)
    offset = 16 + len(source)
    assert data[16:offset] == source and data == seal(data[:-4])
    for _ in range(end + 1):  # Include spawn.
        for group in range(19):
            pos = offset
            mask, = unpack_from("<I", data, pos)
            assert group < 18 or mask < 1 << 26
            offset += 4 * (1 + mask.bit_count())
    assert offset == len(data) - 4
    return pos, mask


def check(directory, tmp):
    def run(*args, reject=False):
        inputs = {p: p.read_bytes() for p in args if isinstance(p, Path)}
        result = subprocess.run([directory / "yardcli", *args], capture_output=True, timeout=10)
        for path, original in inputs.items():
            assert path.read_bytes() == original, path
        if reject:
            assert result.returncode > 0 and not result.stdout, args
        else:
            result.check_returncode()
        return result.stdout

    def save(name, data):
        path = tmp / name
        path.write_bytes(data)
        return path

    compare = "--compare-observations"
    held, delivered = directory / "held.gscn", directory / "delivered.gscn"
    fall, win = directory / "fall.gtry", directory / "win.gtry"
    for short, long, end in [(fall, win, 91), (held, delivered, 92)]:
        for source, other, last in [(short, long, end), (long, short, 1286)]:
            data = run("--observe", source)
            assert data == run("--observe", source), source
            last_mask(data, source.read_bytes(), last)
            observed = save(source.stem + ".gobs", data)
            for current in (source, other):
                report = run("--compare", source, current)
                output = run(compare, observed, current)
                assert report and output.endswith(report) and output[:-len(report)].strip(), current

    # Both runs end before the changed input. The complete tape still matters.
    tape = bytearray(held.read_bytes()[:-4])
    tape[28 + 1285] ^= 1
    changed = save("changed.gscn", seal(tape))
    run("--observe", changed)
    run(compare, tmp / "held.gobs", changed, reject=True)

    # Same two removals at spawn, in opposite order.
    a = save("a.gscn", run("--edit", directory / "missing.gscn", "0", "remove", "16"))
    b = save("b.gscn", run("--edit", directory / "empty-cell.gscn", "0", "remove", "2"))
    run(compare, save("a.gobs", run("--observe", a)), b, reject=True)

    scene = delivered.read_bytes()
    data = (tmp / "delivered.gobs").read_bytes()
    pos, mask = last_mask(data, scene, 1286)
    # Supply even the extra payload word. Only the out-of-range bit in the
    # final unpaired row is invalid, well past the paired end at 92.
    bad_mask = seal(data[:pos] + pack("<I", mask | (1 << 26)) + data[pos + 4:-4] + bytes(4))
    revision = replace_word(scene, 8, 2)
    bad_scene = save("revision.gscn", revision)
    run("--observe", bad_scene, reject=True)
    run(compare, tmp / "held.gobs", bad_scene, reject=True)
    rows = 16 + len(scene)
    # The first written spawn word must differ from the initial zero.
    assert unpack_from("<I", data, rows)[0]
    for name, bad in {
        "last-mask": bad_mask,
        "redundant": replace_word(data, rows + 4, 0),
        "version": replace_word(data, 4, 2),
        "revision": seal(data[:16] + revision + data[rows:-4]),
        "crc": data[:-1] + bytes([data[-1] ^ 1]),
        "truncated": data[:-1],
        "short-row": seal(data[:-8]),
        "trailing": seal(data[:-4] + bytes(4)),
    }.items():
        run(compare, save(name + ".gobs", bad), held, reject=True)


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        check(Path(sys.argv[1]).resolve(), Path(temp))
    print("Historical comparisons matched yardcli reports and rejected invalid inputs")
