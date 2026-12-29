"""Exercise the native jump ABI. Leave rows for readings.py and frames for frames.mjs."""
import ctypes as c
import json
import math
from pathlib import Path
from struct import unpack_from
from subprocess import check_output
import sys

if not __debug__:
    raise SystemExit("Verification requires assertions.")

I32, U32, Handle = c.c_int32, c.c_uint32, c.c_uint64
StudyIds, StudyInfo, StudyCamera = Handle * 3, U32 * 3, c.c_float * 3
Camera = c.c_float * 4
Row = I32 * 40
WORDS = 32 + 65536 * 10
ORBIT = (1.1, 0.56, 1, 16/9)


def library(root):
    lib = c.CDLL(str(root / "jump.so"))
    words = [c.POINTER(I32), c.c_size_t]
    floats = [c.POINTER(c.c_float), c.c_size_t]
    lib.jump_load.argtypes = [Handle] + words
    lib.jump_load.restype = Handle
    lib.jump_later.argtypes = [Handle]
    lib.jump_later.restype = Handle
    lib.jump_drop.argtypes = [Handle]
    lib.jump_drop.restype = None
    lib.jump_save.argtypes = [Handle, c.POINTER(c.c_uint8), c.c_size_t]
    lib.jump_save.restype = I32
    study = [c.POINTER(Handle), c.c_size_t, c.POINTER(U32), c.c_size_t] + floats
    data = [c.POINTER(c.c_uint8), c.c_size_t]
    lib.jump_study_save.argtypes = study + data
    lib.jump_study_open.argtypes = data + study
    lib.jump_study_save.restype = lib.jump_study_open.restype = I32
    lib.jump_texture.argtypes = [Handle, c.POINTER(U32), c.c_size_t]
    lib.jump_texture.restype = c.c_bool
    lib.jump_view.argtypes = [Handle, U32] + words
    lib.jump_view.restype = c.c_bool
    lib.jump_frame.argtypes = [Handle, Handle, U32, U32] + floats * 2
    lib.jump_frame.restype = I32

    # A refused ABI call and a trap both return zero.
    def checked(result, function, args):
        assert not lib.blood_last_trap_code(), function.__name__
        return result

    for fn in (lib.jump_load, lib.jump_later, lib.jump_drop, lib.jump_save,
               lib.jump_texture, lib.jump_view, lib.jump_frame,
               lib.jump_study_save, lib.jump_study_open):
        fn.errcheck = checked
    return lib


def close(a, b):
    return math.isclose(a, b, abs_tol=1e-5, rel_tol=1e-6)


def matches(a, b):
    return len(a) == len(b) and all(map(close, a, b))


def check_orbit(data, camera):
    yaw, pitch, zoom, aspect = camera
    forward = (math.cos(yaw)*math.cos(pitch), -math.sin(pitch), -math.sin(yaw)*math.cos(pitch))
    assert all(close(data[3+4*i], forward[i]) for i in range(3))
    assert data[15] == 0
    scale = min(2.26, 1.86*aspect) * zoom
    assert close(math.hypot(*data[0:12:4]), scale/aspect)
    assert close(math.hypot(*data[1:12:4]), scale)


def check_section(data, row):
    # Moving along Z must change depth only. Equal distances along X and Y
    # must cover equal pixel spans, even on a non-square canvas.
    assert data[0] > 0 and close(data[0] * data[31], data[5])
    assert data[10] < 0 and data[15] == 1
    assert all(data[i] == 0 for i in (1, 3, 4, 7, 8, 9, 11))
    # Find the actual front corners in world space without relying on vertex order.
    points = [(data[i] + data[16], data[i+1] + data[17], data[i+2] + data[18])
              for i in range(32, len(data), 10) if data[i+9] == 11]
    for start in (24, 33):
        lo, bottom, _, hi, top, front = [v / 36000 for v in row[start:start+6]]
        for x in (lo, hi):
            for y in (bottom, top):
                assert any(math.dist(p, (x, y, front)) < 1e-5 for p in points), (x, y, front)


def check_studies(root, lib, ids):
    names = ("original", "trial", "later")
    original, trial, later = (ids[name] for name in names)
    live = StudyIds(original, trial, later)
    info = StudyInfo(180, 58, 5)
    pose = StudyCamera(-1.25, 0.5, 2)
    out = (c.c_uint8 * 2097152)()
    restored, view, camera = StudyIds(), StudyInfo(), StudyCamera()

    def save(handles, capacity=len(out)):
        return lib.jump_study_save(handles, 3, info, 3, pose, 3, out, capacity)

    assert not save(StudyIds(original, ids["visual"], later))  # Dropped revision.
    assert not save(StudyIds(original, later, trial))
    n = save(live)
    assert 0 < n <= len(out)
    custom = bytes(out[:n])
    assert unpack_from("<3I3f", custom, 12) == (*info, *pose)
    assert not save(live, n-1)
    data = (c.c_uint8 * n).from_buffer_copy(custom)
    data[n-1] ^= 1
    assert not lib.jump_study_open(data, n, restored, 3, view, 3, camera, 3)
    data[n-1] ^= 1
    assert not lib.jump_study_open(data, n-1, restored, 3, view, 3, camera, 3)
    for nids, ninfo, ncam in ((2, 3, 3), (3, 2, 3), (3, 3, 2)):
        assert not lib.jump_study_open(data, n, restored, nids, view, ninfo, camera, ncam)
        assert not lib.jump_study_save(live, nids, info, ninfo, pose, ncam, out, len(out))
    assert not any(restored)

    def round_trip(raw, count, expected_info, expected_camera):
        data = (c.c_uint8 * len(raw)).from_buffer_copy(raw)
        assert lib.jump_study_open(data, len(raw), restored, 3, view, 3, camera, 3) == count
        assert view[:] == expected_info
        assert camera[:] == expected_camera
        assert len(set(restored[:count])) == count and not any(restored[count:])
        assert set(restored[:count]).isdisjoint(ids.values())
        assert lib.jump_study_save(restored, 3, view, 3, camera, 3, out, len(raw)) == len(raw)
        assert bytes(out[:len(raw)]) == raw
        for name, handle in zip(names, restored[:count]):
            size = lib.jump_save(handle, out, len(out))
            assert bytes(out[:size]) == (root / f"{name}.gscn").read_bytes()
            row = Row()
            assert lib.jump_view(handle, 59, row, len(row))
            rows = (root / f"{name}.rows").read_bytes()
            assert bytes(row) == rows[59*c.sizeof(Row):60*c.sizeof(Row)]
            lib.jump_drop(handle)
            assert not lib.jump_view(handle, 59, row, len(row))

    for count in (3, 2, 1):
        args = ["original.pack", "trial.pack", "--later"][:count]
        raw = check_output([root / "deckcli", "--study", "59", *args], cwd=root, timeout=10)
        round_trip(raw, count, [59, 59 if count == 3 else 0, 0], StudyCamera(1.92, 0.18, 1.12)[:])
        (root / f"cli-{count}.fjmp").write_bytes(raw)
    round_trip(custom, 3, info[:], pose[:])
    assert save(live) == n and bytes(out[:n]) == custom
    (root / "native.fjmp").write_bytes(custom)


def verify(root):
    lib = library(root)
    frame = (c.c_float * WORDS)()
    rgba = (U32 * 1024)()
    saved = (c.c_uint8 * 4096)()
    row = Row()
    ids = {None: 0}
    cases = []

    def load(source, raw):
        pack = (I32 * (len(raw)//4)).from_buffer_copy(raw)
        return lib.jump_load(source, pack, len(pack))

    def paint(handle, other, at, flags=0, camera=ORBIT):
        return lib.jump_frame(handle, other, at, flags, Camera(*camera), 4, frame, WORDS)

    def capture(name, other, at, flags=0, camera=ORBIT):
        n = paint(ids[name], ids[other], at, flags, camera)
        assert 0 < n <= 65536 and n % 3 == 0, (name, at, flags, n)
        data = frame[:32 + 10*n]
        assert all(map(math.isfinite, data))
        assert close(data[19], at/60) and close(data[31], camera[3])
        assert close(data[27], min(2.26, 1.86*camera[3]) * camera[2])
        assert lib.jump_view(ids[name], at, row, 40)
        if flags & 5 == 5:  # Solid bodies in side projection.
            check_section(data, row)
        else:
            check_orbit(data, camera)
        if not flags & 4:
            feet = [(row[24]+row[27])/72000, row[25]/36000, (row[26]+row[29])/72000]
            assert all(close(data[16+i] + data[20+i], feet[i]) for i in range(3))
        (root / f"frame-{len(cases)}.f32").write_bytes(memoryview(frame).cast("B")[:4*len(data)])
        cases.append((name, other, at, flags, camera))
        return data

    packs = {name: (root / f"{name}.pack").read_bytes() for name in ("original", "visual", "trial")}
    for name, raw in packs.items():
        handle = load(ids.get("original", 0), raw)
        assert handle and handle not in ids.values(), name
        ids[name] = handle
    packs["later"] = packs["trial"]
    trial = ids["trial"]
    discarded = lib.jump_later(trial)
    assert discarded and discarded not in ids.values()
    lib.jump_drop(discarded)
    later = lib.jump_later(trial)
    assert later and later != discarded and later not in ids.values()
    ids["later"] = later
    assert not lib.jump_later(0) and not lib.jump_later(discarded) and not lib.jump_later(later)
    assert not lib.jump_view(discarded, 1, row, 40)

    for name, end in (("original", 180), ("visual", 180), ("trial", 98), ("later", 180)):
        handle, raw = ids[name], packs[name]
        n = lib.jump_save(handle, saved, len(saved))
        assert bytes(saved[:n]) == (root / f"{name}.gscn").read_bytes()
        assert lib.jump_texture(handle, rgba, len(rgba))
        assert all(pixel == (rgb | 0xff000000)
                   for pixel, rgb in zip(rgba, (U32 * 1024).from_buffer_copy(raw, 44)))
        with (root / f"{name}.rows").open("wb") as rows:
            for at in range(end + 1):
                assert lib.jump_view(handle, at, row, 40) and row[0] == at, (name, at)
                rows.write(row)
        assert not lib.jump_view(handle, end + 1, row, 40)
        assert not paint(handle, 0, end + 1)

    original, stale = ids["original"], ids["visual"]
    capture("original", None, 0)
    base = capture("original", None, 1)
    visual = capture("visual", None, 1)
    assert matches(base[:32], visual[:32]) and not matches(base[32:], visual[32:])
    for at, flags in ((58, 0), (59, 1), (59, 5), (60, 5), (98, 4), (98, 0)):
        left = capture("original", "trial", at, flags)
        right = capture("trial", "original", at, flags)
        # The feet and actor status belong to each pane, even with one camera.
        assert matches(left[:20], right[:20]) and matches(left[24:32], right[24:32])
    # Once the other run ends, following falls back to the surviving actor.
    solo = capture("original", None, 180)
    assert matches(capture("original", "trial", 180)[:20], solo[:20])
    capture("original", "trial", 180, 2, (6.28, 1.57, 0.25, 1/64))
    capture("trial", None, 98, 4, (-6.28, -1.57, 4, 64))

    capture("trial", "later", 59, 5)
    capture("later", "trial", 59, 5)
    capture("later", "trial", 180)
    lib.jump_drop(stale)
    check_studies(root, lib, ids)
    raw = (root / "original.pack").read_bytes()
    assert not load(original, raw[:-4])
    assert not load(original, b"FWA2" + raw[4:])
    assert not load(original, (root / "beacon.pack").read_bytes())
    assert not load(stale, raw) and not lib.jump_view(stale, 1, row, 40)
    assert not lib.jump_save(stale, saved, len(saved)) and not lib.jump_texture(stale, rgba, 1024)
    assert not paint(stale, 0, 1) and not paint(original, stale, 1)
    assert not paint(original, original, 1) and not paint(original, 0, 1, 8)
    assert not paint(original, 0, 1, 0, (0, 0, math.nan, 1))
    lib.jump_drop(trial)
    assert not lib.jump_later(trial)
    n = lib.jump_save(later, saved, len(saved))
    assert bytes(saved[:n]) == (root / "later.gscn").read_bytes()
    lib.jump_drop(later)
    n = lib.jump_save(original, saved, len(saved))
    assert bytes(saved[:n]) == (root / "original.gscn").read_bytes()
    n = paint(original, 0, 1)
    assert matches(frame[:32 + 10*n], base)
    lib.jump_drop(original)
    (root / "frames.json").write_text(json.dumps(cases))
    print(f"Verified native recordings, textures, 642 boundaries and {len(cases)} frames.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True))
