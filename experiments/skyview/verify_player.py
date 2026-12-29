"""Exercise the Skyview player ABI on native and offline Chrome."""
import base64
import ctypes as c
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

FIELDS = """
revision boundary end planned status outcome practice trial writable running slow grace
remaining pending dwell departure press launch pad from_lift support floor
eligible pressed jump walked_off before_grace before_pending x z y velocity
overlap steer_x steer_z queued replay
""".split()
WORDS = 36
SAMPLE, LIVE = range(2)
PUMP, RUN, PAUSE, SLOW, STEP, SEEK, GRACE, LIFT, DISCARD, STEER = range(10)
FLYING, FELL, DOCKED = range(3)


def scenario():
    # Each row specifies the call, expected return and selected snapshot fields.
    def sample(op, arg=0, result=1, stale=False, **fields):
        return (SAMPLE, op, arg, stale), result, fields

    def live(op, arg=0, result=1, **fields):
        return (LIVE, op, arg, False), result, fields

    yield sample(SEEK, 0, boundary=0, pressed=0, x=0, support=0)
    yield sample(SEEK, 261, boundary=261)
    yield sample(STEP, boundary=262, walked_off=1, support=11)
    yield sample(SEEK, 266, pressed=1, eligible=0)
    yield sample(GRACE, result=0, stale=True)
    yield sample(SEEK, 305, result=0)
    yield sample(SEEK, -1, result=0)
    yield sample(99, result=0)
    yield sample(RUN, 1, result=0)
    yield sample(STEER, 2, result=0)
    yield sample(SLOW, 2, result=0)
    yield sample(SLOW, 1, slow=1)
    yield sample(RUN, running=1)
    yield sample(PUMP, 66_666_666, 0)
    yield sample(PUMP, 1, 1, boundary=267)
    yield sample(STEP, result=0)
    yield sample(SEEK, 266, result=0)
    yield sample(GRACE, result=0)
    yield sample(LIFT, result=0)
    yield sample(PAUSE, running=0)
    yield sample(SLOW, 0, slow=0)
    yield sample(SEEK, 266, boundary=266)
    for op, trial, grace, departure in [(GRACE, 1, 4, 261), (LIFT, 2, 3, 262)]:
        yield sample(op, trial=trial, grace=grace, departure=departure, boundary=266,
                     running=0, end=351, outcome=DOCKED, press=265, launch=265,
                     pad=321, eligible=1, jump=1, pending=0)
        yield sample(op, result=0)
        yield sample(SEEK, 322, boundary=322, floor=22)
        yield sample(SEEK, 351, boundary=351, status=DOCKED, dwell=8, replay=0)
        yield sample(DISCARD, trial=0)
    yield sample(DISCARD, result=0)

    # Follow route(264). Release jump after 100 ns, before the next tick.
    yield live(RUN, running=1)
    yield live(STEER, 2, steer_x=1)
    yield live(PUMP, 400_000_000, 24, boundary=264, departure=261, remaining=1)
    yield live(STEER, 2 | 16, queued=1)
    yield live(PUMP, 100, 0)
    yield live(STEER, 32, result=0)
    yield live(STEER, 2, queued=1)
    yield live(PUMP, 16_666_567, 1, boundary=265, press=264, launch=264,
               pressed=1, jump=1, queued=0)
    yield live(PUMP, 300_000_000, 18, boundary=283, pressed=0, x=1)
    yield live(STEER, 4, steer_x=0, steer_z=-1)
    yield live(PUMP, 916_666_667, 55, boundary=338, pad=320, z=-1)
    yield live(STEER, 0, steer_z=0)
    yield live(PUMP, 1_000_000_000, 13, boundary=351, end=351, planned=351,
               running=0, writable=0, status=DOCKED, outcome=DOCKED, dwell=8)
    yield live(RUN, result=0)


def native(root, calls):
    lib = c.CDLL(str(root / "sky.so"))
    u64, i32 = c.c_uint64, c.c_int32
    lib.sky_open.argtypes, lib.sky_open.restype = [i32], u64
    lib.sky_cmd.argtypes, lib.sky_cmd.restype = [u64, u64, i32, i32], c.c_bool
    lib.sky_pump.argtypes, lib.sky_pump.restype = [u64, u64], i32
    lib.sky_read.argtypes, lib.sky_read.restype = [u64, c.POINTER(i32), c.c_size_t], u64
    lib.sky_drop.argtypes, lib.sky_drop.restype = [u64], None
    ids = [lib.sky_open(mode) for mode in (SAMPLE, LIVE)]

    def read(handle):
        out = (i32 * WORDS)(*([-123456] * WORDS))
        revision = lib.sky_read(handle, out, WORDS)
        assert revision and not lib.blood_last_trap_code(), ("native read", handle)
        return [revision, *out]

    try:
        assert all(ids) and ids[0] != ids[1], ("native handles", ids)
        rows = [[None, *map(read, ids)]]
        for mode, op, arg, stale in calls:
            rev = rows[-1][mode + 1][0] - stale
            result = (lib.sky_pump(ids[mode], arg) if op == PUMP else
                      lib.sky_cmd(ids[mode], rev, op, arg))
            assert not lib.blood_last_trap_code(), ("native trap", mode, op, arg)
            rows.append([result, *map(read, ids)])
        dropped = ids.pop()
        lib.sky_drop(dropped)
        assert lib.sky_read(dropped, (i32 * WORDS)(), WORDS) == 0, "native stale read"
        assert lib.sky_pump(dropped, 1) == -1, "native stale pump"
        assert not lib.sky_cmd(dropped, rows[-1][2][0], PAUSE, 0), "native stale pause"
        assert read(ids[SAMPLE]) == rows[-1][1], "native drop changed sample"
        return rows
    finally:
        for handle in ids:
            if handle:
                lib.sky_drop(handle)


BROWSER = """
async ({wasm, calls, words}) => {
    const bytes = Uint8Array.from(atob(wasm), c => c.charCodeAt(0))
    const {instance: {exports: api}} = await WebAssembly.instantiate(bytes)
    api.__wasm_call_ctors()
    const ptr = api.blood_alloc(words * 4, 4) >>> 0
    if (!ptr) throw Error("sky_read allocation failed")
    const ids = [api.sky_open(0), api.sky_open(1)]
    if (!ids.every(Boolean) || ids[0] === ids[1]) throw Error("Invalid Wasm handles")
    const buffer = () => new Int32Array(api.memory.buffer, ptr, words)
    function read(id) {
        buffer().fill(123456)
        const revision = api.sky_read(id, ptr, words)
        if (!revision) throw Error("Wasm sky_read failed for " + id)
        return [Number(revision), ...buffer()]
    }
    const rows = [[null, ...ids.map(read)]]
    for (const [mode, op, arg, stale] of calls) {
        const revision = BigInt(rows.at(-1)[mode + 1][0]) - BigInt(stale)
        const result = op === 0 ? api.sky_pump(ids[mode], BigInt(arg))
                               : api.sky_cmd(ids[mode], revision, op, arg)
        rows.push([result, ...ids.map(read)])
    }
    const dropped = ids.pop()
    api.sky_drop(dropped)
    if (api.sky_read(dropped, ptr, words) !== 0n || api.sky_pump(dropped, 1n) !== -1 ||
        api.sky_cmd(dropped, BigInt(rows.at(-1)[2][0]), 2, 0))
        throw Error("Wasm accepted a dropped handle")
    if (read(ids[0]).some((word, i) => word !== rows.at(-1)[1][i]))
        throw Error("Wasm drop changed sample")
    api.sky_drop(ids[0])
    api.blood_free(ptr, words * 4)
    return rows
}
"""


def chrome(root, calls):
    wasm = base64.b64encode((root / "sky.wasm").read_bytes()).decode("ascii")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        try:
            page = browser.new_page(offline=True)
            return page.evaluate(BROWSER, dict(wasm=wasm, calls=calls, words=WORDS))
        finally:
            browser.close()


def check(snapshot, where, **expected):
    actual = dict(zip(FIELDS, snapshot, strict=True))
    for field, value in expected.items():
        assert actual[field] == value, f"{where} {field}: expected {value}, got {actual[field]}"


def verify(root):
    steps = list(scenario())
    calls = [call for call, _, _ in steps]
    rows = native(root, calls)
    web = chrome(root, calls)
    assert len(rows) == len(steps) + 1
    for i, (local, remote) in enumerate(zip(rows, web, strict=True)):
        where = f"step {i} {calls[i-1] if i else 'open'}"
        assert local[0] == remote[0], (where, "native/Chrome result", local[0], remote[0])
        for name, a, b in zip(("sample", "live"), local[1:], remote[1:], strict=True):
            check(b, f"{where} Chrome {name} vs native", **dict(zip(FIELDS, a, strict=True)))
    _, original, practice = rows[0]
    check(original, "sample", revision=2, boundary=266, end=304, planned=360, practice=0,
          status=FLYING, outcome=FELL, trial=0, running=0, grace=3, pending=3,
          departure=261, press=265, launch=-1, pad=-1, from_lift=1, eligible=0,
          pressed=1, jump=0, replay=1)
    check(practice, "live", revision=241, boundary=240, end=240, practice=1,
          running=0, writable=1, departure=-1, press=-1, launch=-1)
    for i, (call, expected, fields) in enumerate(steps, 1):
        mode, op, _, _ = call
        where = f"step {i} {call}"
        result, *after = rows[i]
        before = rows[i-1][1:]
        assert result == expected, (where, "expected", expected, "got", result)
        assert after[1-mode] == before[1-mode], (where, "other handle changed")
        if not expected:
            assert after == before, (where, "state changed", before, after)
        if op == DISCARD and expected:
            assert after[mode][1:] == original[1:], (where, "discard lost original")
        delta = expected if op in (PUMP, STEP, SEEK, GRACE, LIFT, DISCARD) else 0
        check(after[mode], where, revision=before[mode][0] + delta, **fields)
    print(f"Native and offline Chrome agree on {len(rows)*2} player snapshots and all command results.")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Usage: python verify_player.py BIN_DIR (assertions required)")
    verify(Path(sys.argv[1]).resolve(strict=True))
