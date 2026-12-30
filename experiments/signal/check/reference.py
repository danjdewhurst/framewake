"""Independent scalar and replay checks. No renderer code or generated tables."""

import math
import statistics
import struct
import zlib

NAMES = ("yard", "sky")
MODES = ("off", "on")
TILES = (0x185035, 0x347959, 0x499c80, 0x65b7a2, 0x7a2bc1, 0x9d48d2, 0xc06941, 0xde8a86)
PALETTES = (
    (0x112435, 0x143953, 0x186679, 0x36a998, 0x90edbc, 0xffde68, 0xff8a41, 0xff5240),
    (0x191c42, 0x293870, 0x3650a2, 0x5f65cc, 0xc478cc, 0xff9d87, 0xffdd9b, 0xffffda),
)
FIELDS = ("game tick enabled upload texture_bytes allocs heap_bytes copies "
          "submit_ns frame_ns query_ns").split()


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def clamp(x):
    return min(1, max(0, x))


def cubic(low, high, x):
    t = clamp((x-low)/(high-low))
    return t*t*(3-2*t)


def reference(game, mode, u, v):
    # Derive depth from the authored planes, never from the sampled texture.
    index = int(4*u) + 4*int(2*v)
    distance = 2 + index + 7*(index % 3)/64
    red, green, blue = TILES[index].to_bytes(3, "big")
    base = (red+1+index, green+1, blue+1)
    if mode == 1:
        return base
    if mode == 2:
        return (round(255*clamp(1-distance/10.6)),)*3
    r, g, b = (x/255 for x in base)
    if game == 0:
        near = clamp(.5 + (5.3-distance)*.22)
        light = .25*r + .6*g + .15*b
        shade = .74*near + .24*light
        gain = .63 + .51*light
        offset = .26*near*(1-cubic(.02, .09, abs((2*distance) % 1 - .5)))
    else:
        level = clamp(.5 + (5.3-distance)*.32)
        shade = .65*level + .28*g
        gain = .58 + .55*b
        contour = cubic(.32, .49, abs((4*distance) % 1 - .5))
        stripe = .5 + .5*math.cos(28*math.tau*(u+v))
        offset = level*(.31*contour + .09*stripe)
    ink = PALETTES[game][min(7, int(clamp(shade)*8))].to_bytes(3, "big")
    return tuple(round(255*clamp(x/255*gain+offset)) for x in ink)


def chart(image, game, mode, width):
    height = 256
    check(len(image) == width*height*4, "chart size")
    maximum, samples, seen = 0, 0, set()
    radius = .175 * width
    for y in range(height):
        for x in range(width):
            # Pixel centres inside the monitor, clear of its decorative rim.
            dx = (x+.5 - .79*width)/radius
            dy = (y+.5 - .51*height)/radius
            # Stay at least 1.75 pixels clear of the rim, including its derivative width.
            if dx*dx + dy*dy > min(.83, .869 - 1.75/radius)**2:
                continue
            u, v = .5+dx*.51, .5+dy*.51*width/height
            seen.add((int(4*u), int(2*v)))
            expected = reference(game, mode, u, v)
            at = (width*y+x)*4
            actual = image[at:at+3]
            error = max(abs(a-b) for a, b in zip(expected, actual))
            check(error <= 1 and image[at+3] == 255,
                  ("chart", game, mode, x, y, list(actual), expected))
            maximum = max(maximum, error)
            samples += 1
    check(len(seen) == 8 and samples > width*width*.06, "incomplete chart")
    return {"pixels": samples, "max_error": maximum}


def summary(rows):
    expected = [(g, start+i, (i+j) % 2) for g, start in enumerate((30, 263))
                for i in range(30) for j in range(2)]
    check([tuple(row[:3]) for row in rows] == expected, "frame order or coverage")
    for i, row in enumerate(rows):
        check(len(row) == len(FIELDS) and row[3] > 0 and row[4] == row[2]*403232, ("payload", row))
        check(0 <= row[8] <= row[9] and row[9] > 0, ("time", row))
        check(row[10] is None or 0 <= row[10] <= row[9]+1e6, ("timer", row))
        if row[2]:
            check(row[3] > rows[i ^ 1][3], ("missing upload", row))
        check(row[5:8] == [0, 0, 0], ("unexpected frame allocation or copy", row))
    result = {}
    for g, name in enumerate(NAMES):
        for enabled, mode in enumerate(MODES):
            selected = [row for row in rows if row[0] == g and row[2] == enabled][6:]
            report = {"frames": len(selected), "upload": statistics.median(r[3] for r in selected)}
            for key in FIELDS[-3:]:
                values = [r[FIELDS.index(key)] for r in selected if r[FIELDS.index(key)] is not None]
                report[key] = {"valid": len(values), "median": statistics.median(values) if values else None}
            result[name+"-"+mode] = report
    return result


def compare(linux, web):
    for raw in (linux, web):
        check(len(raw) == 640*360*4, "frame size")
    deltas = [abs(x-y) for i, (x, y) in enumerate(zip(linux, web)) if i % 4 != 3]
    mean = math.fsum(deltas)/len(deltas)
    fraction = sum(x > 24 for x in deltas)/len(deltas)
    check(mean < 2 and fraction < .02, ("device mismatch", mean, fraction))
    return {"mean_rgb_error": mean, "fraction_above_24": fraction, "max_error": max(deltas)}


def png(path, pixels):
    """Encode the unmodified GL bytes in top-to-bottom display order."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    width, height = 640, 360
    stride = width * 4
    data = b"".join(b"\0"+pixels[y*stride:(y+1)*stride] for y in reversed(range(height)))
    header = struct.pack(">2I5B", width, height, 8, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
                     chunk(b"IDAT", zlib.compress(data)) + chunk(b"IEND", b""))
