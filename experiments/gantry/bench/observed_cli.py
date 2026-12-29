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


def scene_bytes(source):
    if source.startswith(b"GTRY"):
        # The same controls with an empty edit list.
        return seal(b"GSCN" + source[4:24] + bytes(4) + source[24:-4])
    return source


def last_mask(data, source, end):
    source = scene_bytes(source)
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


def corrupt_last_row(data, scene, end):
    # Supply even the extra payload word. Only the out-of-range bit in the
    # final mask is invalid, and the outer CRC still matches.
    pos, mask = last_mask(data, scene, end)
    return seal(data[:pos] + pack("<I", mask | (1 << 26)) + data[pos + 4:-4] + bytes(4))


def check(directory, tmp):
    def run(*args, reject=False):
        inputs = {p: p.read_bytes() for p in args if isinstance(p, Path)}
        result = subprocess.run([directory / "yardcli", *args], capture_output=True, timeout=10)
        for path, original in inputs.items():
            assert path.read_bytes() == original, path
        if reject:
            assert result.returncode > 0 and result.stderr and not result.stdout, args
        else:
            result.check_returncode()
        return result.stdout

    def save(name, data):
        path = tmp / name
        path.write_bytes(data)
        return path

    compare = "--compare-observations"
    explain = "--explain-observations"
    replay = "--replay-observations"
    inspect = "--inspect-observations"
    trace = "--trace-observations"

    def reject_pair(left, right):
        for command in (compare, explain):
            run(command, left, right, reject=True)

    held, delivered = directory / "held.gscn", directory / "delivered.gscn"
    fall, win = directory / "fall.gtry", directory / "win.gtry"
    for short, long, end in [(fall, win, 91), (held, delivered, 92)]:
        for source, other, last in [(short, long, end), (long, short, 1286)]:
            data = run("--observe", source)
            assert data == run("--observe", source), source
            last_mask(data, source.read_bytes(), last)
            observed = save(source.stem + ".gobs", data)
            assert run(replay, observed) == scene_bytes(source.read_bytes())
            assert run(trace, observed, "0", str(last)) == run("--trace", source, "0", str(last))
            run(trace, observed, "0", str(last+1), reject=True)
            run(inspect, observed, str(last+1), reject=True)
            for current in (source, other):
                report = run("--compare", source, current)
                output = run(compare, observed, current)
                assert report and output.endswith(report) and output[:-len(report)].strip(), current
                before, after = (3, 4) if source == short else (4, 3)
                detail = (f"Courier first change at boundary 33, field=grace, recorded={before}, current={after}.\n"
                          f"Trace first change at boundary 1, field=rules.grace, recorded={before}, current={after}.\n")
                expected = output if source == current else output + detail.encode()
                assert run(explain, observed, current) == expected

    # A changed edit list is legal only when both sides run on this build.
    moved = save("moved.gscn", run("--edit", fall, "32", "shift-cm", "2", "-150", "-50", "0"))
    controls = save("controls", bytes([1, 17, 1, 5, 0]))
    driven = run("--drive", moved, "32", controls)
    custom = save("custom.gobs", run("--observe", save("driven.gscn", driven)))
    assert run(replay, custom) == driven
    reject_pair(tmp / "fall.gobs", moved)
    run("--explain", tmp / "fall.gobs", moved, reject=True)
    assert run("--explain", fall, moved) == run("--compare", fall, moved) + (
        b"Shared inputs=91, unused controls on left=1195, right=0.\nControls matched.\n"
        b"Courier first change at boundary 50, field=bounds.lo.y, left=-29340, right=-28800.\n"
        b"Trace first change at boundary 50, field=motion.bounds.lo.y, left=-29340, right=-28800.\n"
        b"Collider 2 first change at boundary 33, field=bounds.lo.x, left=194400, right=140400.\n")

    # Replace a word that is already present in the spawn delta. Use no
    # inputs so that no incoming trace refers to a changed collider ID.
    recipe = save("spawn.gscn", seal(held.read_bytes()[:16] + pack("<III", 0, 3, 0)))
    data = run("--observe", recipe)
    spawn = save("spawn.gobs", data)
    assert run(replay, spawn) == recipe.read_bytes()
    fields = run(inspect, spawn, "0").splitlines()
    assert fields[:3] == [b"Recorded simulation=1, course=1, grace=3.",
                          b"Boundary 0 of 0, controls=0.", b"Spawn. No incoming input or trace."]
    assert [f for f in fields if f.startswith(b"Trace ")] == [b"Trace incoming=0"]
    assert b"Courier bounds.lo.x=-10800" in fields
    assert b"Collider 1 filter.mask=4294967295" in fields
    assert sum(f.startswith(b"Collider ") for f in fields) == 23*16
    assert run(trace, spawn, "0", "0") == run("--trace", recipe, "0", "0")

    def spawn_word(word, original, value):
        pos = 16 + len(recipe.read_bytes())
        for _ in range(word // 32):
            pos += 4 * (1 + unpack_from("<I", data, pos)[0].bit_count())
        bit = 1 << (word % 32)
        mask = unpack_from("<I", data, pos)[0]
        assert mask & bit
        pos += 4 * (1 + (mask & (bit - 1)).bit_count())
        assert unpack_from("<I", data, pos)[0] == original
        return save("changed.gobs", replace_word(data, pos, value))

    changed = spawn_word(90 + 22 * 16, 23, 0xffffffff)
    fields = run(inspect, changed, "0").splitlines()
    assert b"Collider 4294967295 present=1" in fields
    assert not any(f.startswith(b"Collider 23 ") for f in fields)
    assert run(explain, changed, recipe).endswith(
        b"Collider 23 first change at boundary 0, field=present, recorded=absent, current=1.\n")
    changed = spawn_word(95, 0xffffffff, 0x80000000)
    assert b"Collider 1 filter.mask=2147483648" in run(inspect, changed, "0").splitlines()
    assert run(explain, changed, recipe).endswith(
        b"Collider 1 first change at boundary 0, field=filter.mask, recorded=2147483648, current=4294967295.\n")

    # Both runs end before the changed input. The complete tape still matters.
    tape = bytearray(held.read_bytes()[:-4])
    tape[28 + 1285] ^= 1
    changed = save("changed.gscn", seal(tape))
    run("--observe", changed)
    reject_pair(tmp / "held.gobs", changed)

    # Same two removals at spawn, in opposite order.
    a = save("a.gscn", run("--edit", directory / "missing.gscn", "0", "remove", "16"))
    b = save("b.gscn", run("--edit", directory / "empty-cell.gscn", "0", "remove", "2"))
    reject_pair(save("a.gobs", run("--observe", a)), b)

    scene = delivered.read_bytes()
    data = (tmp / "delivered.gobs").read_bytes()
    bad_mask = corrupt_last_row(data, scene, 1286)
    revision = replace_word(scene, 8, 2)
    bad_scene = save("revision.gscn", revision)
    run("--observe", bad_scene, reject=True)
    reject_pair(tmp / "held.gobs", bad_scene)
    rows = 16 + len(scene)
    # Even with a valid outer checksum, the embedded recording needs its own CRC.
    broken_scene = scene[:-1] + bytes([scene[-1] ^ 1])
    # The first written spawn word must differ from the initial zero.
    assert unpack_from("<I", data, rows)[0]
    for name, bad in {
        "last-mask": bad_mask,
        "redundant": replace_word(data, rows + 4, 0),
        "version": replace_word(data, 4, 2),
        "revision": seal(data[:16] + revision + data[rows:-4]),
        "inner-crc": seal(data[:16] + broken_scene + data[rows:-4]),
        "crc": data[:-1] + bytes([data[-1] ^ 1]),
        "truncated": data[:-1],
        "short-row": seal(data[:-8]),
        "trailing": seal(data[:-4] + bytes(4)),
    }.items():
        invalid = save(name + ".gobs", bad)
        reject_pair(invalid, held)
        run(replay, invalid, reject=True)
        run(trace, invalid, "0", "0", reject=True)
        run(inspect, invalid, "0", reject=True)

    # An old course may have had a deck which this build cannot remove.
    # Keep the stored rows intact and reseal both levels of the recipe.
    missing = replace_word(scene, 28 + 1286 + 8, 500)
    run(replay, save("no-deck.gobs", seal(data[:16] + missing + data[rows:-4])), reject=True)
    run(replay, fall, reject=True)
    run(replay, str(tmp), reject=True)
    oversized = tmp / "oversized.gobs"
    with oversized.open("wb") as f:
        f.truncate(89_495_305)  # EVIDENCE_LIMIT + 1
    run(replay, str(oversized), reject=True)
    for args in [(trace, "2", "1"), (trace, "0"), (inspect, "0", "0"),
                 (inspect, "-1"), (inspect, "+1"), (inspect, "18446744073709551616")]:
        run(args[0], tmp / "held.gobs", *args[1:], reject=True)


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        check(Path(sys.argv[1]).resolve(), Path(temp))
    print("Historical comparisons matched yardcli reports and rejected invalid inputs")
