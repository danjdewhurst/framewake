"""Check yardcli --drive against the public GTRY and GSCN formats."""

import subprocess
import sys
from pathlib import Path
from struct import pack, unpack_from
from tempfile import TemporaryDirectory
from zlib import crc32

if not __debug__:
    raise SystemExit("Verification requires assertions.")


def seal(body):
    return body + pack("<I", crc32(body))


def recording(source, controls, edits=()):
    header = source[:16] + pack("<I", len(controls)) + source[20:24]
    if source.startswith(b"GSCN"):
        header += pack("<I", len(edits))
    return seal(header + controls + b"".join(edits))


def check(cli, tmp):
    source = tmp / "original"
    raw = tmp / "controls.bin"
    trial = tmp / "trial"

    def run(*args):
        return subprocess.check_output([cli, *args], timeout=10)

    def drive(data, at, controls, expected):
        source.write_bytes(data)
        raw.write_bytes(controls)
        result = subprocess.run([cli, "--drive", source, str(at), raw],
                                capture_output=True, timeout=10)
        case = (data[:4], at, len(controls), result.returncode, result.stderr)
        assert source.read_bytes() == data and raw.read_bytes() == controls, case
        if expected is None:
            assert result.returncode == 1 and result.stderr.strip() and not result.stdout, case
        else:
            assert result.returncode == 0 and result.stdout == expected, case
        return result.stdout

    def trace(data, boundary):
        trial.write_bytes(data)
        rows = run("--trace", trial, str(boundary), str(boundary)).splitlines()
        return rows[1].split(b"\t")

    demo = run("--record", "4")
    buttons = demo[24:-4]
    assert demo[:4] == b"GTRY" and len(buttons) == 1286
    held = run("--record-scene", "12", "4")
    # Each hold is a 12-byte removal followed by a 64-byte stationary spawn.
    hold = (held[-80:-68], held[-68:-4])
    assert held[:4] == b"GSCN" and held == recording(held, buttons, hold)
    assert [unpack_from("<III", edit) for edit in hold] == [(12, 0, 1), (12, 1, 1)]

    source.write_bytes(held)
    edited = run("--edit", source, "120", "remove", "16")
    all_edits = (*hold, pack("<III", 120, 0, 16))
    assert edited == recording(held, buttons, all_edits)
    for at in (0, 12, 119, 120, 121):
        drive(edited, at, buttons[at:], edited)
    # Boundary t precedes the edits for input t, even at a checkpoint.
    for end in (11, 12, 13, 119, 120):
        reached = hold if end > 12 else ()
        drive(edited, 10, buttons[10:end], recording(edited, buttons[:end], reached))
    drive(edited, 120, b"", recording(held, buttons[:120], hold))
    drive(edited, 120, b"\x3f", recording(edited, buttons[:120] + b"\x3f", all_edits))

    # Missing the jump ends the trial before the scheduled cell removal.
    missed = bytearray(buttons[:92])
    missed[36] &= ~16
    fallen = drive(edited, 36, missed[36:], recording(edited, missed, hold))
    assert trace(fallen, 92)[-1] == b"1"
    drive(edited, 36, missed[36:] + b"\0", None)

    zero = run("--record-scene", "0", "4")
    drive(zero, 0, b"", recording(zero, b""))
    at_spawn = (zero[-80:-68], zero[-68:-4])
    first = drive(zero, 0, buttons[:1], recording(zero, buttons[:1], at_spawn))
    assert trace(first, 1)[3:5] == [b"1", b"0"]

    for win, fall, end, edits in (
        (demo, run("--record", "3"), 91, ()),
        (held, run("--record-scene", "12", "3"), 92, hold),
    ):
        drive(win, 120, buttons[120:], win)
        drive(win, 1286, b"", None)
        drive(fall, end, b"\0", None)
        drive(fall, end + 1, b"", None)
        drive(fall, 12, buttons[12:end + 1], None)
        short = drive(fall, 12, buttons[12:end], recording(fall, buttons[:end], edits))
        assert trace(short, end)[-1] == b"1"

        # Extend a truncated fall to delivery without changing grace. Only
        # the jump bit moves, from input 36 to input 35.
        earlier = bytearray(buttons)
        earlier[35] |= 16
        earlier[36] &= ~16
        source.write_bytes(fall)
        expected = run("--move-jump", source, "36", "35")
        assert expected == recording(fall, earlier, edits)
        delivered = drive(short, 35, earlier[35:], expected)
        assert trace(delivered, 1286)[-2:] == [b"31", b"3"]
        drive(short, 35, earlier[35:] + b"\0", None)

        # Check the whole source, even discarded bytes beyond the fall.
        for offset in (1, 1285):
            bad = bytearray(buttons)
            bad[offset] = 64
            drive(recording(fall, bad, edits), 12, b"", None)
        drive(fall[:-1], 0, b"", None)
        drive(win, -1, b"", None)
        drive(win, 1, b"\x40", None)
        drive(win, 1, b"\0\xff", None)

        empty = drive(win, 0, b"", recording(win, b""))
        drive(empty, 0, bytes(range(64)), recording(win, bytes(range(64))))
        idle = drive(empty, 0, b"\0", recording(win, b"\0"))
        full = drive(idle, 1, bytes(35999), recording(win, bytes(36000)))
        drive(full, 35999, b"\0", full)
        drive(full, 36000, b"", None)
        drive(idle, 1, bytes(36000), None)
        drive(empty, 0, bytes(36001), None)

    # A second removal has a valid encoding but cannot execute, even if
    # the fork would otherwise discard it.
    invalid = recording(held, buttons, (hold[0], hold[0]))
    for at in (0, 13):
        drive(invalid, at, b"", None)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        check(Path(sys.argv[1]).resolve(), Path(directory))
    print("Verified manual branches, edit boundaries and rejected inputs in GTRY and GSCN.")
