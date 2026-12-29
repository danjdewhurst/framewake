"""Compare every jump inspector reading with the deckjump proof recordings."""

from pathlib import Path
from struct import Struct, pack, unpack_from
import sys
from zlib import crc32

ROW = Struct("<40i")
FIELDS = """boundary end status deck first.collider first.actor first.trace first.contact
first.blocked control support floor requested.x requested.y requested.z resolved.x
resolved.y resolved.z x.low x.high y.low y.high z.low z.high actor.low.x actor.low.y
actor.low.z actor.high.x actor.high.y actor.high.z velocity.x velocity.y velocity.z
deck.low.x deck.low.y deck.low.z deck.high.x deck.high.y deck.high.z eligible""".split()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, f"{path.name} exceeds {limit} bytes")
    return data


def recording(path, limit):
    data = read(path, limit)
    require(len(data) >= 4 and crc32(data[:-4]) == unpack_from("<I", data, -4)[0],
            f"{path.name} bad CRC or truncated")
    return data


def recipe(path, raised, delayed):
    # Pin the complete proof input, including unused controls after the fall.
    data = recording(path, 616)
    header = pack("<4s6I", b"GSCN", 1, 1, 1, 180, 3, 25)
    controls = bytes([1, 17] if delayed else [17, 1]) + bytes([1]) * 58 + bytes(120)
    removals = b"".join(pack("<3I", 0, 0, i) for i in range(1, 24))
    y = 9000 if raised else 0
    boxes = [(1, -115200, -18000, -79200, 72000, 0, 79200),
             (90, 163800, y - 18000, -104400, 444600, y, 104400)]
    spawns = b"".join(pack("<16i", 0, 1, i, 0, 0, 1, -1, *box, 0, 0, 0)
                      for i, *box in boxes)
    require(data[:-4] == header + controls + removals + spawns, f"unexpected {path.name}")
    # After input zero both solids are stationary. All other slots are empty.
    tiles = [word for i, *box in boxes for word in (i, 0, 0, 0, 1, -1, *box, 0, 0, 0, 0)]
    return data, tiles + [0] * (30 * 16)


def observations(path, scene, tiles, end):
    header = pack("<4s3I", b"GOBS", 1, len(scene), end) + scene
    data = recording(path, len(header) + (end + 1) * 2484 + 4)
    require(data.startswith(header), f"{path.name} header or embedded recipe mismatch")
    offset = len(header)
    row = [0] * 602
    history = []
    for t in range(end + 1):
        where = f"{path.name} boundary {t}"
        for base in range(0, 602, 32):
            require(offset + 4 <= len(data) - 4, f"{where} missing mask")
            mask, = unpack_from("<I", data, offset)
            offset += 4
            require(mask >> (602 - base) == 0, f"{where} invalid mask")
            while mask:
                bit = mask & -mask
                index = base + bit.bit_length() - 1
                require(offset + 4 <= len(data) - 4, f"{where} missing delta")
                value, = unpack_from("<i", data, offset)
                offset += 4
                require(row[index] != value, f"{where} redundant delta at word {index}")
                row[index] = value
                mask ^= bit
        fell = int(row[1] < -216000)
        require(fell == (t == end and end < 180), f"{where} unexpected fall state")
        require(row[14:19] == [t, 0, 0, fell, int(t > 0)],
                f"{where} invalid tick, cells, status or trace flag")
        if t:
            require(row[90:] == tiles, f"{where} unexpected colliders")
            require(row[19:33] == history[-1][:14] and row[68:82] == row[:14]
                    and row[48:54] == row[:6], f"{where} discontinuous trace")
            require(all(row[i] - row[19+i] == row[54 + i % 3] for i in range(6)),
                    f"{where} inconsistent resolved move")
            require(row[36] == floor(row[19:25], row) and not any(row[37:40])
                    and all(i in (0, 1, 90) for i in row[57:63]), f"{where} invalid contacts")
            control = scene[28 + t - 1]
            require(row[33:36] == [control & 1, 0, control >> 4] and row[40] in (0, 1),
                    f"{where} invalid input or eligibility")
        else:
            require(not any(row[19:90]), f"{where} unexpected spawn trace")
            require(row[90::16] == list(range(1, 24)) + [0] * 9 and not any(row[458:]),
                    f"{where} invalid course IDs or padding")
        history.append(row.copy())
    require(offset == len(data) - 4, f"{path.name} extra observation bytes")
    return history


def floor(actor, row):
    # Lowest accepted solid ID with positive X/Z overlap and a flush top.
    for i in range(90, 602, 16):
        if row[i] and not row[i+3] and row[i+4] and row[i+5] & 1:
            x, _, z, right, top, far = row[i+6:i+12]
            if (actor[1] == top and actor[0] < right and actor[3] > x
                    and actor[2] < far and actor[5] > z):
                return row[i]
    return 0


def differences(original, current):
    first = [-1] * 5
    for t, (a, b) in enumerate(zip(original, current)):
        contacts = a[36:40] != b[36:40] or a[57:63] != b[57:63]
        blocked = any((p != q or r != s) and (p, q) != (r, s)
                      for p, q, r, s in zip(a[45:48], a[54:57], b[45:48], b[54:57]))
        changes = (a[90:] != b[90:], a[:18] != b[:18], a[18:90] != b[18:90], contacts, blocked)
        for i, changed in enumerate(changes):
            if changed and first[i] == -1:
                first[i] = t
    return first


def check(root):
    histories = {}
    for name, source, end, markers in (
        ("original", "original", 180, [-1] * 5),
        ("visual", "original", 180, [-1] * 5),
        ("trial", "original", 98, [1, 59, 59, 59, 59]),
        ("later", "trial", 180, [-1, 1, 1, 1, 1]),
    ):
        scene, tiles = recipe(root / f"{name}.gscn", name in ("trial", "later"), name == "later")
        history = observations(root / f"{name}.gobs", scene, tiles, end)
        histories[name] = history
        first = differences(histories[source], history)
        require(first == markers, f"{name} unexpected first differences {first}")
        deck = history[1][106:122]  # The intended deck is absent at spawn.
        size = ROW.size * len(history)
        data = read(root / f"{name}.rows", size)
        require(len(data) == size, f"{name}.rows expected {size} bytes, got {len(data)}")
        for t, (row, actual) in enumerate(zip(history, ROW.iter_unpack(data), strict=True)):
            control = scene[28 + t - 1] if t else -1
            expected = (t, end, history[-1][17], deck[0], *first, control, row[36], floor(row, row),
                        *row[45:48], *row[54:63], *row[:9], *deck[6:12], row[40])
            for field, want, got in zip(FIELDS, expected, actual, strict=True):
                require(want == got, f"{name} boundary {t} {field}: expected {want}, got {got}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -EB readings.py DIR")
    try:
        check(Path(sys.argv[1]))
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None
    print("Verified all 40 inspector fields at 642 recorded boundaries.")
