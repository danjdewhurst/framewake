"""Check native player comparisons against yardcli --explain."""

import ctypes as ct
import os
import re
import subprocess
import sys
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from zlib import crc32

if not __debug__:
    raise SystemExit("Verification requires assertions.")


def native(path):
    lib = ct.CDLL(path.resolve())
    handle, u, ptr, size = ct.c_uint64, ct.c_uint32, ct.c_void_p, ct.c_size_t
    lib.yard_new.argtypes = []
    lib.yard_new.restype = handle
    lib.yard_drop.argtypes = [handle]
    lib.yard_drop.restype = None
    lib.yard_command.argtypes = [handle, u, u]
    lib.yard_pump.argtypes = [handle, u]
    lib.yard_view.argtypes = [handle, ptr, size, ptr, size]
    lib.yard_prepare.argtypes = lib.yard_compare.argtypes = [handle, ptr, size]
    lib.yard_comparison.argtypes = [handle, ptr, size]
    lib.yard_save.argtypes = lib.yard_comparison_change.argtypes = [handle, u, ptr, size]
    return lib


def oracle(report):
    def numbers(line):
        return map(int, re.findall(r"\d+", line))

    _, _, _, _, tails, inputs, controls, *details = report.splitlines()
    left, right = numbers(tails)
    shared, unused_left, unused_right = numbers(inputs)
    words = [shared, unused_left, unused_right, -1, -1, 0, 0, 0, -1, -1, -1, 0]
    if not shared:
        assert controls == "No controls ran on both sides."
    elif controls != "Controls matched.":
        count, first, a, b, last = numbers(controls)
        words[3:8] = first, last, count, a, b
    changes = [b"", b"", b""]
    for line in details:
        match = re.fullmatch(r"(Courier|Trace|Collider)(?: (\d+))? first change at boundary (\d+), "
                             r"field=(\S+), left=(\S+), right=(\S+)\.", line)
        assert match, line
        group, collider, boundary, field, a, b = match.groups()
        index = ("Courier", "Trace", "Collider").index(group)
        words[8 + index] = int(boundary)
        if collider:
            words[11] = int(collider)
        changes[index] = f"{field} {a} > {b}".encode("ascii")
    return words, changes, shared + left, shared + right


def check(lib, session, source, candidate, report):
    words, changes, source_end, end = oracle(report)
    summary = (ct.c_int32 * 12)()

    def finish(status):
        for _ in range(32):  # At most 1,286 inputs in these fixtures.
            if status <= 1:
                break
            status = lib.yard_pump(session, 64)
        assert status == 1, status

    def snapshot():
        view, tiles = (ct.c_int32 * 64)(), (ct.c_int32 * 207)()
        assert lib.yard_view(session, view, len(view), tiles, len(tiles)) == 1
        return view[:]

    def seek(at):
        assert lib.yard_command(session, 1, at) == 1
        view = snapshot()
        assert view[0] == at
        return view

    def output(fn, selector):
        buf = ct.create_string_buffer(68800)
        n = fn(session, selector, buf, len(buf))
        assert 0 <= n <= len(buf)
        return buf[:n]

    finish(lib.yard_prepare(session, source, len(source)))
    shared = words[0]
    seeks = [shared, min(shared + 1, end), end, 0, 36, shared, end]
    poses = {t: seek(t) for t in sorted(set(seeks)) if t <= source_end}
    original = seek(32)
    assert lib.yard_compare(session, candidate, len(candidate)) == 2
    assert lib.yard_comparison(session, summary, 12) == 0
    finish(2)
    seen = {}
    for at in seeks:
        view = seek(at)
        assert view == seen.setdefault(at, view), at
        assert (view[24], view[27], view[49]) == (end, 1, source_end)
        assert view[10] == (at <= source_end)
        if at <= source_end:
            pose = poses[at]
            assert view[11:14] == pose[4:7] and view[22:24] == [pose[3], pose[15]]
        assert lib.yard_comparison(session, summary, 12) == 1
        assert summary[:] == words, (summary[:], words)
    for group, expected in enumerate(changes, 1):
        actual = output(lib.yard_comparison_change, group)
        assert actual == expected, (group, actual, expected)
    assert output(lib.yard_save, 0) == candidate
    assert output(lib.yard_save, 1) == source
    assert lib.yard_command(session, 6, 0) == 1
    assert lib.yard_comparison(session, summary, 12) == 0
    assert output(lib.yard_save, 0) == source
    assert snapshot() == original
    for group in range(1, 4):
        assert output(lib.yard_comparison_change, group) == b""


def check_host(directory, source, candidate, report, *, explicit=False, reject=None):
    words, fields, _, _ = oracle(report)
    with TemporaryDirectory() as tmp:
        command = [directory / "gantry", "--test-pair", "--open", source, "--compare", candidate]
        a, b = "gantry-source" + source.suffix, "gantry" + candidate.suffix
        if explicit:
            a, b = "source copy", "visible copy"
            command.extend(["--save", b, "--save-source", a])
        if reject:
            path, replayed = reject
            command.extend(["--reject", path])
        lines = subprocess.check_output(command, cwd=tmp, timeout=20,
                                        env=dict(os.environ, SDL_VIDEODRIVER="offscreen",
                                                 LIBGL_ALWAYS_SOFTWARE="1")).splitlines()
        assert [line for line in lines if line.startswith(b"REPORT ")] == [
            b"REPORT " + b" ".join(str(n).encode() for n in words)]
        assert [line for line in lines if line.startswith(b"FIELD ")] == [
            b"FIELD " + field.upper().replace(b"_", b"-") for field in fields]
        if reject:
            assert f"REJECTED after {replayed} controls".encode() in lines
        assert (Path(tmp) / a).read_bytes() == source.read_bytes()
        assert (Path(tmp) / b).read_bytes() == candidate.read_bytes()


def main(directory):
    lib = native(directory / "yard.so")
    for left, right in [
        ("fall.gtry", "win.gtry"),
        ("fall.gtry", "catch.gscn"),
        ("held.gscn", "delivered.gscn"),
        ("delivered.gscn", "fall.gtry"),
        ("win.gtry", "missing.gscn"),
        ("held.gscn", "early.gtry"),
        ("win.gtry", "win.gtry"),
        ("delivered.gscn", "cut.gscn"),
    ]:
        source, candidate = directory / left, directory / right
        report = subprocess.check_output([directory / "yardcli", "--explain", source, candidate],
                                         text=True, timeout=10)
        session = lib.yard_new()
        assert session
        try:
            check(lib, session, source.read_bytes(), candidate.read_bytes(), report)
            check_host(directory, source, candidate, report, explicit=left == right)
        except AssertionError as error:
            raise AssertionError((left, right, error)) from error
        finally:
            lib.yard_drop(session)
    with TemporaryDirectory() as tmp:
        source = directory / "fall.gtry"
        controls = Path(tmp) / "controls.bin"
        controls.touch()
        empty = Path(tmp) / "empty.gtry"
        cli = directory / "yardcli"
        empty.write_bytes(subprocess.check_output([cli, "--drive", source, "0", controls], timeout=10))
        truncated = Path(tmp) / "short.gtry"
        truncated.write_bytes(source.read_bytes()[:-1])
        # Both removals are well formed. The second targets a missing cell
        # during the second batch of replay, after 480 controls were accepted.
        late = Path(tmp) / "late.gscn"
        header = b"GSCN" + source.read_bytes()[4:16] + pack("<III", 482, 3, 2)
        body = header + bytes(482) + pack("<6I", 0, 0, 16, 481, 0, 16)
        late.write_bytes(body + pack("<I", crc32(body)))
        for a, b, reject in ((source, empty, (truncated, 0)), (empty, source, (late, 480))):
            report = subprocess.check_output([cli, "--explain", a, b], text=True, timeout=10)
            check_host(directory, a, b, report, reject=reject)
    print("SDL navigation, HUD values, exact saves and comparison rollback matched the CLI")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
