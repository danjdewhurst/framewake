"""Compare the Linux build with the page: every number, then pixels. Then use the page."""

import base64
import ctypes as c
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

if sys.argv[1:2] == ["--page"]:
    from playwright.sync_api import expect, sync_playwright

HEAD, NUMBERS, END = 40, 40 + 4 * 20, 960
TICKS = (0, 200, 420, 656, END)
NOTHING = (c.c_uint8 * 1)()


class Solver:
    """One world of solver.so, as solver.mjs has it for the page."""

    def __init__(self, path, workers):
        self.lib, self.workers, self.world = c.CDLL(str(path)), workers, None
        self.lib.sol_name.restype = c.c_char_p
        self.lib.sol_open.restype = c.c_void_p
        self.lib.sol_close.argtypes = [c.c_void_p]
        self.lib.sol_tick.argtypes = [c.c_void_p, c.c_void_p, c.c_int, c.c_int, c.c_void_p, c.c_int]
        self.lib.sol_save.argtypes = self.lib.sol_load.argtypes = [c.c_void_p, c.c_void_p, c.c_int]
        self.name = self.lib.sol_name()
        self.room = (c.c_uint32 * (1 << 17))()
        self.state = (c.c_uint8 * (1 << 20))()

    def close(self):
        if self.world:
            self.lib.sol_close(self.world)
        self.world = None

    def open(self):
        self.close()
        self.world = self.lib.sol_open(self.workers)

    def tick(self, words, build=False):
        n = self.lib.sol_tick(self.world, words, len(words) // 4, build, self.room, len(self.room))
        return None if n < 0 else c.string_at(self.room, 4 * n)

    def save(self):
        n = self.lib.sol_save(self.world, self.state, len(self.state))
        return None if not 0 <= n <= len(self.state) else c.string_at(self.state, n)

    def load(self, data):
        return self.lib.sol_load(self.world, data, len(data)) >= 0


class Yard:
    """A session of hst.so, and the jobs that it has for a solver. With the pack of a person it is on the track."""

    def __init__(self, path, solver, person=None):
        self.lib, self.solver = c.CDLL(str(path)), solver
        name = solver.name if solver else b""
        pointer, size = c.c_void_p, c.c_size_t
        self.lib.hst_open.restype = c.c_uint64
        self.lib.hst_open.argtypes = [pointer, size]
        for call, args in {"drop": [], "job": [], "words": [pointer, size], "bytes": [pointer, size], "done": [c.c_uint32, c.c_bool, pointer, size, pointer, size],
                           "seek": [c.c_uint32, c.c_uint32], "again": [c.c_bool], "write": [pointer, size], "load": [pointer, size, pointer, size],
                           "read": [pointer, size], "state": [pointer, size], "result": [pointer, size], "press": [c.c_uint32]}.items():
            getattr(self.lib, "hst_" + call).argtypes = [c.c_uint64, *args]
        for call in ("seek", "again", "read", "press"):
            getattr(self.lib, "hst_" + call).restype = c.c_bool
        self.lib.hst_track.restype = c.c_uint64
        self.lib.hst_track.argtypes = [pointer, size, pointer, size]
        self.id = self.lib.hst_track(name, len(name), person, len(person)) if person else self.lib.hst_open(name, len(name))
        assert self.id
        self.states = {}

    def get(self, call, kind):
        n = getattr(self.lib, call)(self.id, NOTHING, 0)
        room = (kind * max(n, 1))()
        assert getattr(self.lib, call)(self.id, room, n) == n
        return c.string_at(room, n * c.sizeof(kind))

    def work(self):
        while job := self.lib.hst_job(self.id):
            words, data, well = b"", b"", True
            if job == 1:
                self.solver.open()
            elif job == 3:
                well = self.solver.load(self.get("hst_bytes", c.c_uint8))
            elif job == 5:
                data = self.solver.save()
            else:
                words = self.solver.tick(self.get("hst_words", c.c_uint32), job == 2)
                well, words = words is not None, words or b""
            self.lib.hst_done(self.id, job, well, words, len(words) // 4, data or b"", len(data or b""))

    def load(self, file):
        why = c.create_string_buffer(200)
        n = self.lib.hst_load(self.id, file, len(file), why, len(why))
        assert n == 0, why.raw[:n]

    def row(self, take, tick):
        out = (c.c_int32 * NUMBERS)()
        assert self.lib.hst_seek(self.id, take, tick) and self.lib.hst_read(self.id, out, NUMBERS)
        return out

    def look(self, take, tick):
        """What the game is at a boundary, without what is only about the session."""
        v = self.row(take, tick)
        for i in (0, 2, *range(18, 27), 28, 29):
            v[i] = 0
        state = self.get("hst_state", c.c_int32)
        return bytes(v) + struct.pack("<I", len(state) // 4) + state + self.get("hst_result", c.c_uint32)


def parted(row):
    """What the page shows, every number of the game, and the result of the solver."""
    at = 4 * NUMBERS + 4
    end = at + 4 * struct.unpack_from("<I", row, at - 4)[0]
    return row[:at - 4], row[at:end], row[end:]


def runs(trace):
    """The runs and states that trace.mjs saved."""
    blob = trace.read_bytes()
    size = struct.unpack_from("<I", blob)[0]
    head, at = json.loads(blob[4:4 + size]), 4 + size

    def part(n):
        nonlocal at
        at += n
        return blob[at - n:at]
    takes = [(t["file"].encode(), [part(n) for n in t["rows"]]) for t in head["takes"]]
    states = [(s["take"], s["tick"], part(s["parts"]), part(s["bytes"]), [part(n) for n in s["jobs"]]) for s in head["states"]]
    assert at == len(blob) and len(takes) > 5
    return head, takes, states


def numbers(root, pack, trace, course):
    yard_numbers(root, trace)
    track_numbers(root, pack.read_bytes(), course)


def track_numbers(root, person, trace):
    """Each run on the track, and the way on from the middle of a fall."""
    _, takes, states = runs(trace)
    assert len(states) == 3
    end = len(takes[0][1]) - 1
    for workers in (0, 1, 3, 8):
        solver = Solver(root / "solver.so", workers)
        y = Yard(root / "hst.so", solver, person)
        y.work()
        for file, rows in takes:
            y.load(file)
            y.work()
            for tick, row in enumerate(rows):
                assert y.look(1, tick) == row, (workers, tick)
            assert y.row(1, 0)[22] == -1
        for tick in (170, 720, 760):
            assert y.lib.hst_seek(y.id, 0, tick) and y.lib.hst_again(y.id, False)
            y.work()
            v = y.row(0, tick)
            assert v[21] == -1 and v[29] == 0 and v[28] == end and v[20] + v[19] == end and v[20] == tick // 60 * 60
        for take, tick, parts, state, jobs in states:
            goes_on(solver, takes, take, tick, parts, state, jobs)
        y.lib.hst_drop(y.id)
        solver.close()
    alone(root, takes, person)
    print(f"Linux and Wasm have the same {sum(len(rows) - 1 for _, rows in takes)} ticks of {len(takes)} runs on the track, with 0, 1, 3 and 8 workers, and go on the same from {len(states)} states in the middle of a fall.")


def goes_on(solver, takes, take, tick, parts, state, jobs):
    """Linux goes on from a state of the solver in Wasm. Each tick has the same bits."""
    solver.open()
    assert solver.tick(parts, True) == b"" and solver.load(state) and solver.save() == state
    for k, words in enumerate(jobs):
        assert solver.tick(words) == parted(takes[take][1][tick + 1 + k])[2], (take, tick + k)


def yard_numbers(root, trace):
    head, takes, states = runs(trace)
    assert len(states) == 3
    # Every run on Linux, with each number of workers.
    for workers in (0, 1, 3, 8):
        solver = Solver(root / "solver.so", workers)
        y = Yard(root / "hst.so", solver)
        y.work()
        for file, rows in takes:
            y.load(file)
            y.work()
            for tick, row in enumerate(rows):
                assert y.look(1, tick) == row, (workers, tick)
            assert y.row(1, 0)[22] == -1
        # From a saved state of its own, up to the last tick.
        for tick in (199, 700):
            assert y.lib.hst_seek(y.id, 0, tick) and y.lib.hst_again(y.id, False)
            y.work()
            v = y.row(0, tick)
            assert v[21] == -1 and v[29] == 0 and v[28] == END and v[20] + v[19] == END and v[20] == tick // 60 * 60
        # And a late end of the longest run, which goes on from tick 1,690.
        whole, late = takes[head["late"] - 2], takes[head["late"]]
        y.load(whole[0])
        y.work()
        assert y.row(1, 1690)[2] == 2400
        for keys in json.loads(late[0])["keys"][1690:]:
            assert y.lib.hst_press(y.id, keys)
            y.work()
        for tick, row in enumerate(late[1]):
            assert y.look(1, tick) == row, (workers, tick)
        # And from a state of the other host.
        for take, tick, parts, state, jobs in states:
            goes_on(solver, takes, take, tick, parts, state, jobs)
            # A state that ends too early, or is of other bodies.
            solver.open()
            assert solver.tick(parts, True) == b"" and not solver.load(state[:-1])
        y.lib.hst_drop(y.id)
        solver.close()
    alone(root, takes)
    ticks = sum(len(rows) - 1 for _, rows in takes)
    print(f"Linux and Wasm have the same {ticks} ticks of {len(takes)} runs: game, bodies, touches, sleep and hits, with 0, 1, 3 and 8 workers.")
    print(f"Linux goes on from {len(states)} states of the Wasm solver, and each tick is the same.")


def still(root, pack, trace, course):
    """The runs of alone.mjs and track.mjs, which need no solver either."""
    for place, name, person in (("yard", trace, None), ("track", course, pack.read_bytes())):
        _, takes, _ = runs(name)
        alone(root, takes, person)
        print(f"Linux and Wasm have the same {sum(len(rows) - 1 for _, rows in takes)} ticks of {len(takes)} runs in the {place} without a solver.")


def alone(root, takes, person=None):
    """Without any solver, the keys and what a file says give the same game."""
    y = Yard(root / "hst.so", None, person)
    for file, rows in takes:
        y.load(file)
        assert y.lib.hst_job(y.id) == 0
        for tick, row in enumerate(rows):
            assert parted(y.look(1, tick))[1] == parted(row)[1], tick
    y.lib.hst_drop(y.id)



# --- The page -----------------------------------------------------------------------

# Keep the picture after Chrome shows it, so that the test can read it.
KEEP = """const get=HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext=function(type,options) {
        return get.call(this,type,type==='webgl2'?{...options,preserveDrawingBuffer:true}:options)
    }"""


def pixels(page):
    return base64.b64decode(page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, bytes = new Uint8Array(w*h*4)
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,bytes)
        if (gl.getError()) throw Error("readback failed")
        let s = ""
        for (let i=0;i<bytes.length;i+=16384) s += String.fromCharCode(...bytes.subarray(i,i+16384))
        return btoa(s)
    }"""))


def pressed(page, name):
    return page.locator(name).get_attribute("aria-pressed") == "true"


def seek(page, tick):
    page.locator("#time").evaluate("(x,t) => { x.value=t; x.dispatchEvent(new Event('input')) }", tick)
    expect(page.locator("#tick")).to_have_text(str(tick))


def text(page, name):
    return page.locator(name).inner_text()


def at(page):
    return int(text(page, "#tick"))


def facts(page):
    words = page.locator("#facts > *").all_text_contents()
    return dict(zip(words[::2], words[1::2]))


def shown(page):
    return pixels(page), facts(page), page.locator("#log li").all_text_contents()


def quiet(page):
    expect(page.locator("#message")).to_be_hidden()


def later(page, tick):
    page.wait_for_function("t => Number(document.querySelector('#tick').textContent)>=t", arg=tick)


def settled(page):
    """The picture has the size of its place again."""
    page.wait_for_function("() => { const x = document.querySelector('canvas'); return Math.abs(x.width/x.height-x.clientWidth/x.clientHeight)<.01 }")


def pause(page):
    if page.locator("#play").get_attribute("aria-label") == "Pause":
        page.click("#play")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Play")


def file(page, where):
    with page.expect_download() as saved:
        page.click("#save")
    saved.value.save_as(where / "hoist.json")
    return json.loads((where / "hoist.json").read_bytes())


def give(page, data):
    page.set_input_files("#file", {"name": "hoist.json", "mimeType": "application/json", "buffer": data})


def cells(data):
    """The mean colours of squares of 4 by 4 pixels. Only Chrome smooths the edges, so single pixels
    differ where the picture is the same."""
    lines = [[data[y * 2560 + k:(y + 1) * 2560:4] for k in range(3)] for y in range(360)]
    return [sum(sum(lines[y + j][k][x:x + 4]) for j in range(4)) / 16 for y in range(0, 360, 4) for k in range(3) for x in range(0, 640, 4)]


def pictures(page, root, place="yard", ticks=TICKS):
    native = subprocess.check_output([root / "hoist", *(["--track"] if place == "track" else []), "--check"], timeout=60,
                                     env={**os.environ, "SDL_VIDEODRIVER": "offscreen", "LP_NUM_THREADS": "2"})
    size = 640 * 360 * 4
    assert len(native) == size * len(ticks)
    page.locator("canvas").evaluate("x => { x.style.width='640px'; x.style.height='360px' }")
    worst = 0
    for i, tick in enumerate(ticks):
        if (i % 2 == 0) != pressed(page, "#solid"):
            page.click("#solid")
        seek(page, tick)
        mine, theirs = pixels(page), native[i * size:(i + 1) * size]
        assert len(mine) == size and len(set(mine)) > 40
        gaps = [abs(x - y) for x, y in zip(cells(mine), cells(theirs))]
        mean, far = sum(gaps) / len(gaps), sum(g > 24 for g in gaps) / len(gaps)
        worst = max(worst, mean)
        assert mean < 1.5 and far < .005, (tick, mean, far)
    print(f"Linux and Chrome show the same {place} in {len(ticks)} views, mean difference of squares of 4 by 4 pixels at most {worst:.2f} of 255.")
    page.locator("canvas").evaluate("x => x.removeAttribute('style')")
    settled(page)
    assert pressed(page, "#solid")


def watch(page):
    """The recording, tick by tick, by the clock and with its own words."""
    seek(page, 600)
    there = shown(page)
    assert there[1]["Stands on"] == "crate 4 at 1.60 m" and there[1]["Load"] == "hangs"
    page.locator("canvas").focus()
    page.keyboard.press("Comma")
    expect(page.locator("#tick")).to_have_text("599")
    page.keyboard.press("Period")
    assert shown(page) == there
    page.click("#play")
    later(page, 610)
    page.click("#play")
    now = at(page)
    page.wait_for_timeout(150)
    assert at(page) == now < END
    seek(page, 656)
    assert any("Crate 4 goes from under the person" in line for line in shown(page)[2])
    assert facts(page)["Stands on"] == "nothing, in the air" and facts(page)["Load"] == "fell"
    seek(page, END)
    assert page.locator("#next").is_disabled()
    page.click("#again")
    expect(page.locator("#source")).to_have_text(f"Played again from the start. All {END} ticks are the same.")
    seek(page, 600)
    assert shown(page) == there
    page.click("#take1")
    expect(page.locator("#title")).to_have_text("Your run")
    assert at(page) == 0 and text(page, "#end") == "0"
    page.click("#take0")


def drive(page, where):
    """Keys, buttons and a finger make ticks of your run, and the same file comes back."""
    recorded = file(page, where)
    seek(page, 400)
    page.locator("canvas").focus()
    page.keyboard.down("ArrowRight")
    later(page, 420)
    page.keyboard.up("ArrowRight")
    page.keyboard.press("r")
    # Time goes on without a key, until somebody stops it.
    later(page, 430)
    pause(page)
    assert text(page, "#title") == "Your run"
    mine = file(page, where)
    n = len(mine["keys"])
    assert n == at(page) and mine["keys"][:400] == recorded["keys"][:400] and mine["checks"][:400] == recorded["checks"][:400]
    # To the right of the screen is west here.
    assert mine["keys"][400] == 1 and set(mine["keys"][400:]) == {0, 1, 256} and mine["keys"][-1] == 0
    assert re.fullmatch(r"Both runs are the same up to tick 4\d\d\.", text(page, "#differs"))
    assert any("Fires a bolt" in line for line in shown(page)[2])
    page.click("#again")
    expect(page.locator("#source")).to_contain_text(f"All {n} ticks are the same")
    # From the other side of the yard the same key goes the other way.
    box = page.locator("canvas").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] * .55
    for _ in range(2):
        page.mouse.move(x - 130, y)
        page.mouse.down()
        page.mouse.move(x + 132, y, steps=3)
        page.mouse.up()
    for name, bit in (("up", 4), ("left", 1), ("crane-left", 32), ("crane-right", 64)):
        button = page.locator(f'[data-way="{name}"]')
        button.hover()
        before = at(page)
        page.mouse.down()
        later(page, before + 4)
        page.mouse.up()
        pause(page)
        assert bit in file(page, where)["keys"][before:], name
    for _ in range(2):
        page.mouse.move(x + 130, y)
        page.mouse.down()
        page.mouse.move(x - 132, y, steps=3)
        page.mouse.up()
    for bit in (16, 128, 256, 512):
        before = at(page)
        page.tap(f'.does[data-place="0"] [data-bit="{bit}"]')
        later(page, before + 2)
        pause(page)
        assert set(file(page, where)["keys"][before:]) - {0} == {bit}, bit
    expect(page.locator("#facts")).to_contain_text("fell")
    # Enter on a button is a tap, and space on it does not jump.
    for key in ("Enter", "Space"):
        before = at(page)
        page.locator('.does[data-place="0"] [data-bit="128"]').focus()
        page.keyboard.press(key)
        later(page, before + 2)
        pause(page)
        assert set(file(page, where)["keys"][before:]) - {0} == {128}, key
    # Back to an earlier tick. What came after it goes.
    saved, was = file(page, where), shown(page)
    end = at(page)
    seek(page, 450)
    page.click("#take0")
    give(page, json.dumps(saved).encode())
    expect(page.locator("#end")).to_have_text(str(end))
    quiet(page)
    seek(page, end)
    assert shown(page) == was and file(page, where) == saved
    seek(page, 450)
    page.locator("canvas").focus()
    page.keyboard.press("x")
    later(page, 453)
    pause(page)
    now = file(page, where)
    assert len(now["keys"]) == at(page) < end and now["keys"][:450] == saved["keys"][:450] and now["keys"][450] == 512


def without(page, where):
    """The solver goes, and the game goes on."""
    page.click("#take0")
    seek(page, 500)
    stood = facts(page)["Stands on"]
    assert stood == "crate 4 at 1.60 m"
    page.click("#solver")
    assert not pressed(page, "#solver") and page.locator("#again").is_disabled()
    page.locator("canvas").focus()
    page.keyboard.press("e")
    later(page, 506)
    pause(page)
    there = facts(page)
    assert there["Stands on"] == stood and there["Solver"] == "none at this tick"
    expect(page.locator("#source")).to_contain_text("No solver made this tick")
    end = at(page)
    # It cannot go on from a tick that it did not make, and it can from one before.
    page.click("#solver")
    page.keyboard.press("p")
    later(page, end + 3)
    pause(page)
    assert facts(page)["Solver"] == "none at this tick"
    seek(page, 480)
    page.locator("canvas").focus()
    page.keyboard.press("e")
    later(page, 484)
    pause(page)
    assert "awake" in facts(page)["Solver"]
    # As in the guide: on at tick 620 without the solver, and with it after that.
    page.click("#take0")
    seek(page, 620)
    page.click("#solver")
    page.locator("canvas").focus()
    page.keyboard.press("x")
    later(page, 660)
    pause(page)
    assert facts(page)["Stands on"] == stood and facts(page)["Load"] == "fell"
    page.click("#solver")
    seek(page, 620)
    page.locator("canvas").focus()
    page.keyboard.press("x")
    later(page, 660)
    pause(page)
    assert any("Crate 4 goes from under the person" in line for line in shown(page)[2])
    page.click("#again")
    expect(page.locator("#source")).to_contain_text(f"All {at(page)} ticks are the same.")


def seal(run):
    """The checksum of a file, as session.blood has it."""
    h = 0xcbf29ce484222325
    boxes = [v for b in run["boxes"] for v in (b["tick"], b["id"], len(b["at"]), *b["at"])]
    for v in (len(run["keys"]), len(run["boxes"]), *run["keys"], *boxes, *run["checks"]):
        h = ((h ^ (v & 0xffffffff)) * 0x100000001b3) % 2**64
    run["sum"] = max(1, h >> 32 ^ h & 0xffffffff)


def files(page, where):
    page.click("#take0")
    good = json.dumps(file(page, where)).encode()
    other = json.loads(good)
    other["checks"][299] ^= 1
    seal(other)
    for data, say in ((b"{}", "no run"), (b"\xff\xfe", "no run"), (good[:-3], "no run"), (b"", "no run"), (b" " * 4_000_001, "too large"),
                      (good.replace(b'"format": "hoist 2"', b'"format": "hoist 1"'), "no run"), (good.replace(b'"keys": [0', b'"keys": [4096'), "damaged")):
        before = shown(page)
        give(page, data)
        expect(page.locator("#message")).to_contain_text(say)
        assert shown(page) == before
    give(page, good)
    expect(page.locator("#title")).to_have_text("Your run")
    quiet(page)
    assert text(page, "#end") == str(END) and text(page, "#differs") == "Your run is the same as the recording."
    # From the tick on at which a solver does not agree, the file's own boxes go on.
    give(page, json.dumps(other).encode())
    expect(page.locator("#source")).to_contain_text("From tick 300 on")
    seek(page, 600)
    assert facts(page)["Stands on"] == "crate 4 at 1.60 m" and facts(page)["Solver"] == "none at this tick"


def device(page):
    """The graphics device goes and comes back."""
    settled(page)
    before = shown(page)
    page.evaluate("""() => {
        window.loss = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        loss.loseContext()
    }""")
    expect(page.locator("#message")).to_contain_text("Waiting for graphics")
    page.evaluate("loss.restoreContext()")
    quiet(page)
    assert shown(page) == before


def reachable(page, names, size):
    for name in names:
        hit = page.locator(name).first.evaluate("""x => {
            const r = x.getBoundingClientRect(), at = document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)
            return r.left>=0 && r.right<=innerWidth && r.top>=0 && r.bottom<=innerHeight && (x===at || x.contains(at))
        }""")
        assert hit, (size, name)


def sizes(page, does='[data-place="0"]'):
    page.set_viewport_size({"width": 1120, "height": 680})
    here = page.locator(f".does{does} button").count()
    buttons = ["#place0", "#place1", "#again", "#solver", "#solid", "#save", "#open", "#take0", "#take1", "#play", "#prev", "#next", "#time",
               *(f'[data-way="{n}"]' for n in ("up", "left", "down", "right")), *(f".does{does} button:nth-child({n + 1})" for n in range(here))]
    assert here > 4
    for size in [(1120, 680), (390, 844), (320, 568), (740, 375), (568, 320)]:
        page.set_viewport_size({"width": size[0], "height": size[1]})
        settled(page)
        assert page.evaluate("document.body.scrollWidth <= innerWidth && document.body.scrollHeight <= innerHeight"), size
        reachable(page, buttons, size)
        # The panels of the picture lie beside each other.
        boxes = [page.locator(n).bounding_box() for n in (".readout", "#key", ".walk", f".does{does}", "canvas")]
        for i, p in enumerate(boxes[:4]):
            assert p["x"] >= 0 and p["y"] >= boxes[4]["y"] and p["x"] + p["width"] <= size[0], (size, i)
            for j, q in enumerate(boxes[:i]):
                assert p["x"] >= q["x"] + q["width"] or q["x"] >= p["x"] + p["width"] or p["y"] >= q["y"] + q["height"] or q["y"] >= p["y"] + p["height"], (size, i, j)
        page.tap("#solid")
        assert not pressed(page, "#solid") and page.locator("#key").is_hidden()
        page.tap("#solid")


def small(page):
    """The picture in the size that `cells` takes."""
    page.locator("canvas").evaluate("x => { x.style.width='640px'; x.style.height='360px' }")
    page.wait_for_function("() => { const x = document.querySelector('canvas'); return x.width === 640 && x.height === 360 }")
    data = pixels(page)
    page.locator("canvas").evaluate("x => x.removeAttribute('style')")
    settled(page)
    return data


def bare(chrome, root, parked):
    """A browser that cannot run the solver still has the yard and the track."""
    page = chrome.new_page(viewport={"width": 1120, "height": 680})
    page.add_init_script(KEEP)
    page.add_init_script("""const start = WebAssembly.instantiate
        WebAssembly.instantiate = (bytes,needs) => needs?.wasi_snapshot_preview1 ? Promise.reject(Error("No solver here")) : start(bytes,needs)""")
    page.goto((root / "hoist.html").as_uri())
    page.wait_for_selector("body[data-ready]", state="attached")
    expect(page.locator("#message")).to_contain_text("cannot run the solver")
    assert page.locator("#solver").is_disabled() and page.locator("#again").is_disabled()
    give(page, (Path(__file__).parent / "recording.json").read_bytes())
    expect(page.locator("#end")).to_have_text(str(END))
    seek(page, 600)
    assert facts(page)["Stands on"] == "crate 4 at 1.60 m"
    page.click("#place1")
    expect(page.locator("#end")).to_have_text(str(COURSE))
    assert page.locator("#solver").is_disabled()
    give(page, (Path(__file__).parent / "track.json").read_bytes())
    expect(page.locator("#title")).to_have_text("Your run")
    seek(page, COURSE)
    assert facts(page)["Person"] == "stands on the cart" and facts(page)["Course"] == "parked"
    # The cart is drawn where it is solid, with the person on it.
    gaps = [abs(x - y) for x, y in zip(cells(small(page)), parked)]
    assert sum(gaps) / len(gaps) < 1.5 and sum(g > 24 for g in gaps) / len(gaps) < .01, (sum(gaps) / len(gaps), sum(g > 24 for g in gaps) / len(gaps))
    page.close()


# --- The track ------------------------------------------------------------------------
COURSE = 1020
VIEWS = (110, 170, 230, 720, COURSE)


def track(page, root, where):
    """The other place of the page: its own session, keys, files and camera."""
    page.click("#take0")
    seek(page, 600)
    yard = shown(page)
    page.click("#place1")
    expect(page.locator("#end")).to_have_text(str(COURSE))
    assert pressed(page, "#place1") and not pressed(page, "#place0") and at(page) == 0
    assert facts(page)["Person"] == "stands on the ground" and facts(page)["Course"] == "0 of 5 gates"
    pictures(page, root, "track", VIEWS)
    # Back and forth over a fall, and then the whole run again.
    seek(page, 170)
    lies = shown(page)
    assert lies[1]["Person"].startswith("down for ") and "The person trips" in lies[2][0]
    seek(page, 230)
    assert facts(page)["Person"] == "gets up"
    seek(page, 720)
    assert facts(page)["Person"] == "down for 22 ticks" and any("The cart hits the person" in line for line in shown(page)[2])
    seek(page, 170)
    assert shown(page) == lies
    page.click("#again")
    expect(page.locator("#source")).to_have_text(f"Played again from the start. All {COURSE} ticks are the same.")
    seek(page, COURSE)
    assert facts(page)["Person"] == "stands on the cart" and facts(page)["Course"] == "parked"
    # Keys: the left hand drives and the arrows walk. The camera is on the other side here, so away is south.
    for key, bit in (("w", 1024), ("s", 2048), ("x", 4096), ("a", 8192), ("d", 16384), ("t", 32768), ("ArrowUp", 8), ("ArrowLeft", 2), ("Space", 16), ("f", 128)):
        seek(page, 40)
        page.locator("canvas").focus()
        before = at(page)
        page.keyboard.down(key)
        later(page, before + 3)
        page.keyboard.up(key)
        pause(page)
        assert set(file(page, where)["keys"][before:]) - {0} == {bit}, key
        page.click("#take0")
    # The keys of the yard do nothing here.
    seek(page, 40)
    page.locator("canvas").focus()
    for key in ("q", "e", "r"):
        page.keyboard.press(key)
    assert at(page) == 40 and text(page, "#title") == "Recording"
    # A finger drives first, and walks after the switch.
    for name, drives, walks in (("up", 1024, 8), ("left", 8192, 2), ("down", 2048, 4), ("right", 16384, 1)):
        for bit in (drives, walks):
            before = at(page)
            page.tap(f'[data-way="{name}"]')
            later(page, before + 2)
            pause(page)
            assert set(file(page, where)["keys"][before:]) - {0} == {bit}, (name, bit)
            page.click("#who")
    assert text(page, "#who") == "Drive"
    for bit in (4096, 32768):
        before = at(page)
        page.tap(f'.does[data-place="1"] [data-bit="{bit}"]')
        later(page, before + 2)
        pause(page)
        assert set(file(page, where)["keys"][before:]) - {0} == {bit}, bit
    assert facts(page)["Person"].startswith("down for ")
    # Each place keeps its run, and knows a file of the other one.
    mine, saved = shown(page), file(page, where)
    page.click("#place0")
    assert shown(page) == yard and at(page) == 600
    give(page, json.dumps(saved).encode())
    expect(page.locator("#message")).to_have_text("This is a run of the track.")
    assert shown(page) == yard
    page.click("#place1")
    assert shown(page) == mine
    give(page, (Path(__file__).parent / "recording.json").read_bytes())
    expect(page.locator("#message")).to_have_text("This is a run of the yard.")
    give(page, (Path(__file__).parent / "track.json").read_bytes())
    expect(page.locator("#differs")).to_have_text("Your run is the same as the recording.")
    quiet(page)
    # The solver goes in the middle of a fall. The person gets up at a known tick.
    page.click("#take0")
    seek(page, 720)
    page.click("#solver")
    page.locator("canvas").focus()
    page.keyboard.press("w")
    later(page, 800)
    pause(page)
    assert any("The person gets up" in line and line.startswith("788") for line in shown(page)[2]), shown(page)[2]
    page.click("#solver")
    page.click("#take0")
    seek(page, 740)
    device(page)
    sizes(page, '[data-place="1"]')
    page.click("#place0")


def cost(chrome, root, game, solver, pack):
    """What a tick costs, in the same modules on both hosts."""
    here = Path(__file__).parent
    code = "".join((here / n).read_text() for n in ("solver.mjs", "cost.mjs"))
    code = re.sub(r"^import .*$", "", code, flags=re.M).replace("export ", "")
    page = chrome.new_page()
    web = page.evaluate("async ([code,...data]) => { const run = await eval(`(async()=>{${code};return cost})()`); return run(...data.map(t=>Uint8Array.from(atob(t),x=>x.charCodeAt(0)))) }",
                        [code, *(base64.b64encode(p.read_bytes()).decode() for p in (game, solver))])
    person = page.evaluate("async ([code,...data]) => { const run = await eval(`(async()=>{${code};return fixtures})()`); return run(...data.map(t=>Uint8Array.from(atob(t),x=>x.charCodeAt(0)))) }",
                           [code, *(base64.b64encode(p.read_bytes()).decode() for p in (game, solver, pack))])
    page.close()
    rows = [("Chrome", web)]
    for workers in (0, 1, 3):
        rows.append((f"Linux, {workers} workers", json.loads(subprocess.check_output([root / "hoist", "--cost", str(workers)], timeout=120))))
    print("Milliseconds for a tick     solver median / p99 / most     15 or more awake     with the game     without a solver     asked for memory")
    for name, r in rows:
        line = lambda v: f"{v['median']:.3f} / {v['p99']:.3f} / {v['most']:.3f}"
        print(f"{name:24} {line(r['solver']):>28} {line(r['busy']):>26} {r['session']:>11.3f} {r['alone']:>17.4f} {r['asked']['median']:>12.0f}, p99 {r['asked']['p99']:.0f}")
    print(f"Saved state at most {web['state']} bytes, a file {web['file']} bytes. In Chrome the solver has {web['memory'] / 1e6:.1f} MB and the game {web['game'] / 1e6:.1f} MB, or {web['without'] / 1e6:.1f} MB without a solver. Solver ready after {web['ready']:.0f} ms.")
    print("The track, milliseconds      a whole tick, mean     its solver, median / p99 / most")
    for workers in (0, 1, 3):
        r = json.loads(subprocess.check_output([root / "hoist", "--track", "--cost", str(workers)], timeout=120))
        for name in ("still", "cart", "person", "both"):
            v = r[name]
            print(f"{name:8} Linux, {workers} workers {r[name + ' tick']:>12.4f} {v['median']:>20.4f} / {v['p99']:.3f} / {v['most']:.3f}")
    print("         Chrome           " + ", ".join(f"{name} {v:.4f}" for name, v in person.items()))
    print("Bytes: " + ", ".join(f"{p.name} {p.stat().st_size:,}" for p in (game, solver, root / "hst.so", root / "solver.so", root / "hoist.html")))


def pages(root, game, solver, pack):
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as temporary:
        chrome = pw.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        page = chrome.new_page(viewport={"width": 1120, "height": 680}, has_touch=True)
        page.context.set_offline(True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.add_init_script(KEEP)
        page.goto((root / "hoist.html").as_uri())
        page.wait_for_selector("body[data-ready]", state="attached")
        where = Path(temporary)
        pictures(page, root)
        watch(page)
        drive(page, where)
        without(page, where)
        files(page, where)
        device(page)
        sizes(page)
        page.set_viewport_size({"width": 1120, "height": 680})
        settled(page)
        track(page, root, where)
        assert not errors, errors
        page.click("#place1")
        page.click("#take0")
        seek(page, COURSE)
        bare(chrome, root, cells(small(page)))
        print(f"Chrome {chrome.version}: keys, pointer, touch, both takes, the solver off and on, files, lost graphics, no solver at all and five window sizes passed, in the yard and on the track.")
        cost(chrome, root, game, solver, pack)
        chrome.close()


if __name__ == "__main__":
    modes = {"--alone": (6, still), "--numbers": (6, numbers), "--page": (6, pages)}
    if not __debug__ or sys.argv[1:2] == [] or sys.argv[1] not in modes or len(sys.argv) != modes[sys.argv[1]][0]:
        raise SystemExit("Usage: python verify.py --alone BUILD PACK TRACE TRACK_TRACE | --numbers BUILD PACK TRACE TRACK_TRACE | --page BUILD GAME_WASM SOLVER_WASM PACK (assertions required)")
    modes[sys.argv[1]][1](*(Path(a).resolve() for a in sys.argv[2:]))
