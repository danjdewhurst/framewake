"""Synthetic FWA1 colour landmarks for the default 960 by 720 deck orbit."""

import math
import struct


def texel(u, v):
    # Adjacent texels differ sharply even after lighting.
    return (30 + 47*u % 190, 40 + 73*v % 180, 25 + (83*u + 59*v) % 200)


def fixture() -> bytes:
    words = [0x31415746, 0, 1, -75600, -45000, -100, 75600, 45000, 100, 3, 2]
    for v in range(32):
        for u in range(32):
            r, g, b = texel(u, v)
            words.append(r | g << 8 | b << 16)

    # Two panels share a quad and two constant-UV triangles along its top.
    # Scale Z by two to distinguish inverse-transpose from forward normals.
    panel = [10, 12, 0, 1]
    for u, v in ((0, 1), (1, 1), (1, 0), (0, 0)):
        panel.extend([20000*u, 7500-15000*v, 0, 8000*(1-u), 8000*u, 6000,
                      10000*u, 10000*v])
    for uv, corners in ((0, (0, 1, 2)), (10000, (0, 2, 3))):
        for i in corners:
            panel.extend([20000*int(i in (1, 2)), 7500+5000*int(i >= 2), 0,
                          0, 0, 10000, uv, uv])
    panel.extend([0, 1, 2, 0, 2, 3, 4, 5, 6, 7, 8, 9])

    mesh = len(words) + 3*14
    for identity, sign in ((2, 1), (3, -1)):
        words.extend([identity, mesh, sign*10000, 0, 0, sign*1000,
                      0, 10000, 0, 0, 0, 0, 20000, 0])
    words.extend([4, mesh+len(panel), 10000, 0, 0, 0, 0, 10000, 0, 0, 0, 0, 10000, 0])
    words.extend(panel)
    words.extend([4, 6, 0xAD39E7, 0])
    for x, y in ((-21000, -12500), (21000, -12500), (21000, -7500), (-21000, -7500)):
        words.extend([x, y, 0, 0, 0, 10000, 0, 0])
    words.extend([0, 1, 2, 0, 2, 3])
    words[1] = len(words)
    return struct.pack(f"<{len(words)}i", *words)


def check(frame: list[float], rgb: bytes, width: int, height: int):
    if not __debug__:
        raise RuntimeError("Landmark checks require assertions.")
    assert len(rgb) == width*height*3
    # All faces lie on Z=0. The fitted radius is one, so neither fog
    # threshold (distance > 12 or world Y < -2) is reached at this orbit.
    scale = 1 / math.hypot(2.1, 1.25)
    eye = frame[16:19]
    assert math.hypot(*eye) + 1 < 12
    right, forward = frame[28:31], frame[24:27]
    up = [frame[i]/frame[27] for i in (1, 5, 9)]

    def sample(x, y):
        point = [x*scale-eye[0], y*scale-eye[1], -eye[2]]

        def clip(row):
            return sum(a*b for a, b in zip(frame[row:16:4], point))

        px = math.floor(width/2 * (1 + clip(0)/clip(3)))
        py = math.floor(height/2 * (1 - clip(1)/clip(3)))
        assert 0 <= px < width and 0 <= py < height
        # Intersect the pixel-centre ray with the panel. This gives the
        # perspective-correct local coordinates without raster interpolation.
        dx = ((2*px+1)/width - 1)*frame[31]/frame[27]
        dy = (1 - (2*py+1)/height)/frame[27]
        ray = [f + dx*r + dy*t for f, r, t in zip(forward, right, up)]
        hit = [(e - eye[2]*d/ray[2])/scale for e, d in zip(eye, ray)]
        assert math.dist(hit, (x, y, 0)) < 0.02, (px, py, hit)
        return px, py, hit[0], hit[1]

    def expect(pixel, colour, normal=(0, 0, 1)):
        px, py, _, _ = pixel
        x, y, z = normal
        light = max(0, -0.48*x + 0.80*y + 0.36*z)
        wanted = [round(c*(fill + 0.12*y + light*sun))
                  for c, fill, sun in zip(colour, (0.57, 0.68, 0.79), (0.48, 0.36, 0.16))]
        offset = 3*(py*width + px)
        got = list(rgb[offset:offset+3])
        assert max(abs(a-b) for a, b in zip(got, wanted)) <= 2, (px, py, got, wanted)

    for sign in (1, -1):
        # Near corners test orientation. Interior samples stress depth and
        # the varying normal, which stays unnormalised after interpolation.
        for i, j in ((2, 4), (28, 2), (3, 26), (29, 27), (10, 12), (18, 21), (22, 15)):
            pixel = sample(sign*(0.1 + (i+0.5)/16), 0.75 - 1.5*(j+0.5)/32)
            u, v = (sign*pixel[2]-0.1)/2, (0.75-pixel[3])/1.5
            assert abs(32*u-i-0.5) < 0.4 and abs(32*v-j-0.5) < 0.4
            length = math.hypot(8, 3)
            expect(pixel, texel(i, j), (sign*8*(1-u)/length, 8*u/length, 3/length))
        expect(sample(sign*1.5, 0.90), texel(0, 0))
        expect(sample(sign*0.7, 1.10), texel(31, 31))
        expect(sample(sign*1.2, -1), (231, 57, 173))
