"""Compare a Deckview frame with the indexed geometry of a valid FWA1 pack."""

import math


def determinant(a, b, c):
    x, y, z = a[:3]
    return (x * (b[1]*c[2] - b[2]*c[1])
            - y * (b[0]*c[2] - b[2]*c[0])
            + z * (b[0]*c[1] - b[1]*c[0]))


def vertices(pack):
    for draw in range(1035, 1035 + 14 * pack[9], 14):
        mesh = pack[draw + 1]
        count, size, rgb, textured = pack[mesh:mesh + 4]
        rows = [pack[i:i + 4] for i in (draw + 2, draw + 6, draw + 10)]
        a, b, c = rows
        det = determinant(a, b, c)
        indices = mesh + 4 + 8 * count
        for index in pack[indices:indices + size]:
            start = mesh + 4 + 8 * index
            x, y, z, nx, ny, nz, u, v = pack[start:start + 8]
            # Retain the common 10^8 denominator until fitting the frame.
            point = [i*x + j*y + k*z + t*10000 for i, j, k, t in rows]

            # Solve M^T w = n by Cramer's rule. Keep the sign for mirrors.
            n = nx, ny, nz
            w = determinant(n, b, c), determinant(a, n, c), determinant(a, b, n)
            length = math.copysign(math.hypot(*w), det)
            normal = [value / length for value in w]
            if textured:
                surface = [u / 10000, v / 10000, 0, 10]
            else:
                surface = [(rgb >> shift & 255) / 255 for shift in (0, 8, 16)] + [0]
            yield point, normal + surface


def check(pack: list[int], camera: list[float], frame: list[float], rgba: list[int]):
    assert rgba == [0xff000000 | rgb for rgb in pack[11:1035]], "texture"
    expected = list(vertices(pack))
    assert len(frame) == 32 + 10 * len(expected), "frame length"

    yaw, pitch, _, _ = camera
    eye = frame[16:19]
    direction = [-math.cos(yaw)*math.cos(pitch), math.sin(pitch),
                 math.sin(yaw)*math.cos(pitch)]
    distance = math.hypot(*eye)
    assert distance > 0 and math.dist([x / distance for x in eye], direction) < 1e-6, "eye"

    axes = list(zip(*(point for point, _ in expected)))
    centre = [(min(axis) + max(axis)) / 2 for axis in axes]
    # Fit just one signed span. Every other coordinate must agree with it.
    axis = max(range(3), key=lambda i: max(axes[i]) - min(axes[i]))
    values = axes[axis]
    low, high = values.index(min(values)), values.index(max(values))
    lane = 32 + axis
    span = frame[lane + 10*high] - frame[lane + 10*low]
    assert span > 0 and math.isfinite(span), "scale"
    scale = span / (values[high] - values[low])
    for j, values in enumerate(axes):
        assert abs(frame[20+j] - (max(values)-min(values))*scale/2) < 5e-7, "visual extent"
    for i, (point, attributes) in enumerate(expected):
        start = 32 + 10 * i
        position = [(p - mid)*scale - e for p, mid, e in zip(point, centre, eye)]
        for j, want in enumerate(position + attributes):
            got = frame[start + j]
            tolerance = 4e-7 * distance if j < 3 else 1e-7
            assert abs(got - want) <= tolerance, (i, j, got, want)
