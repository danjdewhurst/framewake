"""Exercise the real Studio and exported players with network access disabled."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def download(page, click, button, name):
    with page.expect_download(timeout=15000) as result:
        click(button)
    assert result.value.suggested_filename == name
    return result.value.path().read_bytes()


def attach(page, click, button, name, data):
    with page.expect_file_chooser() as chooser:
        click(button)
    chooser.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})


def first_game(page, click, original, small):
    first = page.get_by_role("combobox", name="First game", exact=True)
    select = page.locator("#profileSelect")
    mote = page.get_by_role("checkbox", name="Mote", exact=True)
    crossing = page.get_by_role("checkbox", name="Crossing", exact=True)
    expect(first).to_have_value("mote")
    mote.press("Space")
    expect(first).to_have_value("crossing")
    expect(first).to_be_disabled()
    select.select_option(label="window")
    expect(first).to_have_value("crossing")
    select.select_option(label="pocket")
    mote.press("Space")
    expect(first).to_have_value("mote")
    assert json.loads(download(page, click, "profileSave", "project.json")) == original

    first.press("ArrowDown")
    expect(first).to_have_value("crossing")
    crossing.uncheck()
    expect(first).to_have_value("mote")
    crossing.check()
    expect(first).to_have_value("crossing")
    project = download(page, click, "profileSave", "project.json")
    assert json.loads(project)["presets"][2]["assets"] == ["crossing", "mote"]

    # A copy made with no level sets has no preference until the first check.
    crossing.uncheck()
    mote.uncheck()
    expect(first).to_have_value("")
    expect(first).to_be_disabled()
    click("profileSave")
    expect(page.locator("#profileStatus")).to_contain_text("Select at least one asset set")
    click("profileCopy")
    mote.check()
    crossing.check()
    expect(first).to_have_value("mote")
    mote.uncheck()
    mote.check()
    expect(first).to_have_value("mote")
    attach(page, click, "profileLoad", "project.json", project)
    expect(page.locator("#profileName")).to_have_value("check")
    expect(first).to_have_value("mote")
    select.select_option(label="pocket")
    expect(first).to_have_value("crossing")
    html = None if small else download(page, click, "profileExport", "pocket.html")
    first.select_option("mote")
    return project, html


def studio(page, click, out, capture, small):
    page.goto((out / "framewake.html").as_uri())
    expect(page.locator("#tick")).to_have_value("38")
    click("exportMenu")
    capture("menu")
    click("profileOpen")
    expect(page.locator("#profileTitle")).to_have_text("Through the arch")
    expect(page.locator("#profileExport")).to_be_disabled()
    original = json.loads((ROOT / "profiles/project.json").read_bytes())
    assert json.loads(download(page, click, "profileSave", "project.json")) == original
    attach(page, click, "profileImport", "game.fwkit", (out / "game.fwkit").read_bytes())
    expect(page.locator("#profileExport")).to_be_enabled()
    select = page.locator("#profileSelect")
    for preset in original["presets"]:
        name = preset["name"]
        select.select_option(label=name)
        if name == "pocket":
            page.locator("#profileDialog").evaluate("d => d.scrollTop = 0")
            capture("presets")
        if small and name != "pocket":
            continue
        file = name + (".html" if preset["target"] == "html" else ".tar")
        assert download(page, click, "profileExport", file) == (out / file).read_bytes()
    reordered = first_game(page, click, original, small)
    status = page.locator("#profileStatus")
    attach(page, click, "profileImport", "damaged.fwkit", b"FWPK")
    expect(status).to_contain_text("complete version 1")
    attach(page, click, "profileLoad", "broken.json", b'{"schema":1}')
    expect(status).to_contain_text("exact schema")
    expect(page.locator("#profileName")).to_have_value("pocket")
    expect(page.locator("#profileExport")).to_be_enabled()

    # Edit the same project. An unavailable host must not silently fall back.
    click("profileCopy")
    name = page.locator("#profileName")
    name.fill("window")
    click("profileSave")
    expect(status).to_contain_text("Duplicate preset")
    name.fill("single")
    page.locator("#profileBudget").fill("22431")
    click("profileSave")
    expect(status).to_contain_text("22,432")
    page.locator("#profileBudget").fill("22432")
    target = page.locator("#profileTarget")
    target.select_option("headless")
    expect(page.locator("#profileDebug")).to_be_visible()
    expect(page.locator("input[name=features][value=controls]")).to_be_disabled()
    click("profileExport")
    expect(status).to_contain_text("Prepare a kit with headless-symbols")
    target.select_option("html")
    expect(page.locator("#profileDebug")).to_be_hidden()
    for field, value in [("features", "trace"), ("notices", "controls"), ("assets", "crossing")]:
        page.locator(f"input[name={field}][value={value}]").uncheck()
    edited = download(page, click, "profileSave", "project.json")
    expected = dict(name="single", target="html", symbols=True, assets=["mote"],
                    notices=["routes"], features=[], budget=22432)
    assert json.loads(edited)["presets"] == original["presets"] + [expected]
    attach(page, click, "profileLoad", "project.json", edited)
    expect(name).to_have_value("check")
    select.select_option(label="single")
    attach(page, click, "profileImport", "game.fwkit", (out / "game.fwkit").read_bytes())
    expect(status).to_contain_text("Kept the current project")
    expect(name).to_have_value("single")
    page.locator("#profileExport").scroll_into_view_if_needed()
    expect(page.locator("#profileExport")).to_be_in_viewport()
    assert page.locator("#profileDialog").evaluate("d => d.scrollWidth <= d.clientWidth")
    html = download(page, click, "profileExport", "single.html")
    page.keyboard.press("Escape")
    expect(page.locator("#profileDialog")).to_be_hidden()
    expect(page.locator("#tick")).to_have_value("38")
    return edited, html, reordered


def compare_edit(page, out, project, html, preset="single"):
    with TemporaryDirectory(dir=out) as work:
        source = Path(work) / "project.json"
        target = Path(work) / (preset + ".html")
        source.write_bytes(project)
        env = dict(os.environ, BLOOD_OFFLINE="1", BLOOD_WASM_LD=shutil.which("wasm-ld"))
        subprocess.run([out / "parcel", "build", source, preset, target],
                       cwd=ROOT, env=env, check=True, timeout=180, stdout=subprocess.DEVNULL)
        assert html == target.read_bytes()
        page.goto(target.as_uri())
        if preset == "pocket":
            expect(page.locator("#active")).to_have_text("crossing-1.fwlb")
            expect(page.locator("#games [aria-pressed=true]")).to_have_text("Crossing")
            page.get_by_role("button", name="Mote", exact=True).click()
            expect(page.locator("#active")).to_have_text("mote-1.fwlb")
            return
        expect(page.locator("#active")).to_have_text("mote-1.fwlb")
        expect(page.locator("#games button")).to_have_count(1)
        for selector in ["#take", "#trace", "#pad"]:
            expect(page.locator(selector)).to_be_hidden()
        assert "Play with the arrows" not in page.locator("#notices").text_content()
        page.locator("#check").click()
        expect(page.locator("#notice")).to_have_text("Verified boundaries 0–137 of mote.")


def original_pixels(out, game, at):
    data = subprocess.check_output([out / "reference", game, "frame", str(at)],
                                   input=(out / "check" / (game + ".fwrn")).read_bytes(), timeout=10)
    return hashlib.sha256(data).hexdigest()


def pixels(page):
    return page.locator("canvas").evaluate("""async canvas => {
        const data = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
        const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", data.data))
        return Array.from(hash, n => n.toString(16).padStart(2, '0')).join('')
    }""")


def bounded_restarts(page):
    # Reuse the exported Wasm module and buffers through the live limit.
    sizes = page.evaluate("""async () => {
        const read = name => Uint8Array.from(atob(document.getElementById(name).textContent), c => c.charCodeAt(0))
        const {instance: {exports: api}} = await WebAssembly.instantiate(read("engine.wasm"))
        api.__wasm_call_ctors()
        const ptr = api.blood_alloc(8192 + 262144, 16) >>> 0, buf = ptr + 8192
        const put = (bytes, at = buf) => new Uint8Array(api.memory.buffer, at, bytes.length).set(bytes)
        const json = read("manifest.json"), decoder = new TextDecoder(), sizes = []
        put(json, ptr)
        for (const [i, name] of ["mote", "crossing"].entries()) {
            const route = read(name + ".fwrn"), level = read(name + "-1.fwlb")
            put(route)
            const id = api.fw_tour_open(ptr, json.length, i, BigInt(i + 1), buf, route.length)
            const check = ok => { if (!ok) throw new Error("Failed restart in " + name) }
            const state = () => {
                const n = api.fw_tour_status(id, false, buf + 8192, 1024)
                return JSON.parse(decoder.decode(new Uint8Array(api.memory.buffer, buf + 8192, n)))
            }
            put(level)
            const prepare = mode => {
                const ticket = api.fw_tour_begin(id, mode)
                check(ticket && api.fw_tour_receive(id, ticket, buf, level.length))
                return ticket
            }
            check(api.fw_tour_finish(id, prepare(0), true) && api.fw_tour_tick(id, true))
            let warm
            for (let tick = 0; tick < 1200; ++tick) {
                const cancelled = prepare(2)
                check(api.fw_tour_finish(id, cancelled, false))
                const ticket = prepare(2)
                check(!api.fw_tour_finish(id, cancelled, true))
                check(state().reserved === 22432 && api.fw_tour_finish(id, ticket, true))
                const s = state()
                check(s.reserved === 7120 && s.boundary === tick + 1)
                if (tick === 31) warm = api.memory.buffer.byteLength
            }
            sizes.push([warm, api.memory.buffer.byteLength])
            check(!api.fw_tour_begin(id, 2) && api.fw_tour_close(id))
        }
        return sizes
    }""")
    assert all(start == end for start, end in sizes), sizes
    print("Wasm linear memory after 32 and 1200 restarts per game", sizes, flush=True)


def cancel_open(page, click, capture, unchanged):
    # Hold real worker replies until the test delivers them, even if the
    # worker has since been terminated. Also exercise a resolved read whose
    # continuation is still queued when cancellation arrives.
    trace = download(page, click, "trace", "mote.jsonl")
    page.evaluate("""() => {
        window.jobs = []
        window.NormalWorker = Worker
        window.Worker = class extends Worker {
            constructor(url) {
                super(url)
                jobs.push(this)
                this.addEventListener("message", event => {
                    event.stopImmediatePropagation()
                    this.deliver = () => this.onmessage(event)
                })
            }
            terminate() { this.stopped = true; super.terminate() }
        }
    }""")
    crossing = page.get_by_role("button", name="Crossing", exact=True)

    def staged(i, game):
        page.wait_for_function("i => !!jobs[i]?.deliver", arg=i)
        expect(page.locator("#at")).to_have_text("Boundary 40 / 137")
        expect(page.locator("#pending")).to_have_text(game + "-1.fwlb")
        expect(page.locator("#amount")).to_have_text("22,432 / 24,576 B")
        expect(page.locator("#cancel")).to_be_visible()
        expect(page.locator("#activate")).to_be_hidden()
        expect(page.locator("#reset")).to_be_disabled()

    click("reset")
    staged(0, "mote")
    click("cancel")
    unchanged()
    crossing.click()
    staged(1, "crossing")
    page.evaluate("jobs[0].deliver()")
    expect(page.locator("#notice")).to_contain_text("Opening crossing-1.fwlb")
    page.evaluate("scrollTo(0,0)")
    capture("opening", full=True)
    page.keyboard.press("Escape")
    expect(page.locator("#notice")).to_contain_text("cancelled")
    unchanged()
    crossing.click()
    staged(2, "crossing")
    page.evaluate("""() => {
        jobs[2].deliver()
        document.getElementById("cancel").click()
        document.getElementById("reset").click()
    }""")
    staged(3, "mote")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    unchanged()
    assert page.evaluate("jobs.every(job => job.stopped)")
    page.evaluate("() => { window.Worker = NormalWorker; delete window.NormalWorker; delete window.jobs }")
    assert download(page, click, "trace", "mote.jsonl") == trace


def player(page, click, out, capture, touch):
    page.goto((out / "pocket.html").as_uri())
    expect(page.locator("main")).to_be_visible()
    assert page.title() == "Through the arch"
    if not touch:
        bounded_restarts(page)
    assert page.evaluate("""async () => {
        const b = Uint8Array.from(atob(document.getElementById('engine.wasm').textContent), c => c.charCodeAt(0))
        const module = await WebAssembly.compile(b)
        return !WebAssembly.Module.imports(module).length && WebAssembly.Module.customSections(module, 'name').length === 1
    }""")
    note = page.locator("#notice")
    active = page.locator("#active")
    at = page.locator("#at")
    click("next")
    first = original_pixels(out, "mote", 40)

    def unchanged():
        expect(at).to_have_text("Boundary 40 / 137")
        expect(active).to_have_text("mote-1.fwlb")
        expect(page.locator("#amount")).to_have_text("7,120 / 24,576 B")
        expect(page.locator("#pending")).to_have_text("None")
        assert pixels(page) == first

    unchanged()
    cancel_open(page, click, capture, unchanged)
    # Opening a whole game also stages its first level before releasing
    # the running game and its canvas.
    page.evaluate("""() => {
        window.first = document.getElementById('crossing-1.fwlb')
        window.first.remove()
    }""")
    page.get_by_role("button", name="Crossing", exact=True).click()
    expect(note).to_contain_text("Missing")
    unchanged()
    page.evaluate("() => { document.body.append(window.first) }")
    # Start and cancel before the worker can post its first result.
    page.evaluate("() => { document.getElementById('load').click(); document.getElementById('cancel').click() }")
    expect(note).to_contain_text("cancelled")
    unchanged()
    click("load")
    expect(page.locator("#activate")).to_be_enabled()
    expect(page.locator("#amount")).to_have_text("22,432 / 24,576 B")
    expect(page.locator("#pending")).to_have_text("mote-2.fwlb")
    expect(page.locator("#step")).to_be_disabled()
    assert pixels(page) == first
    page.evaluate("scrollTo(0,0)")
    capture("player", full=True)
    click("cancel")
    unchanged()
    page.evaluate("""() => {
        window.missing = document.getElementById("mote-2.fwlb")
        window.missing.remove()
    }""")
    click("load")
    expect(note).to_contain_text("Missing")
    unchanged()
    page.evaluate("() => { document.body.append(window.missing) }")
    correct = (out / "check/mote-2.fwlb").read_bytes()
    for bad in [bytes(8193), correct[:-1], (out / "check/crossing-2.fwlb").read_bytes()]:
        attach(page, click, "replace", "candidate.fwlb", bad)
        expect(note).to_contain_text("active level is unchanged")
        unchanged()
    attach(page, click, "replace", "candidate.fwlb", correct)
    expect(page.locator("#activate")).to_be_enabled()
    click("activate")
    expect(at).to_have_text("Boundary 41 / 137")
    expect(active).to_have_text("mote-2.fwlb")
    assert pixels(page) == original_pixels(out, "mote", 41)
    click("step")
    expect(at).to_have_text("Boundary 42 / 137")

    rows = (out / "trace.jsonl").read_bytes().splitlines()
    for game, end in [("mote", 137), ("crossing", 177)]:
        button = page.get_by_role("button", name=game.capitalize(), exact=True)
        button.tap() if touch else button.click()
        expect(active).to_have_text(game + "-1.fwlb")
        click("check")
        expect(note).to_have_text(f"Verified boundaries 0–{end} of {game}.")
        assert pixels(page) == original_pixels(out, game, end)
        log = download(page, click, "trace", game + ".jsonl")
        assert log.splitlines() == [row for row in rows if json.loads(row)["game"] == game]

    click("reset")
    expect(at).to_have_text("Boundary 0 / 177")
    click("next")
    click("take")
    expect(page.locator("#mode")).to_have_text("Live")
    expect(page.locator("#enter")).to_be_enabled()
    if touch:
        click("enter")
    else:
        page.keyboard.press("e")
    expect(active).to_have_text("crossing-2.fwlb")
    assert pixels(page) == original_pixels(out, "crossing", 57)
    click("restart")
    expect(at).to_have_text("Boundary 58 / 1200")
    page.evaluate("scrollTo(0,0)")
    if touch:
        expect(page.locator("#pad")).to_be_in_viewport(ratio=1)
        expect(page.locator("canvas")).to_be_in_viewport(ratio=1)
        expect(page.locator("#enter")).to_be_disabled()
        capture("controls", full=True)
        page.get_by_role("button", name="Left", exact=True).tap()
    else:
        page.keyboard.down("ArrowLeft")
    expect(at).not_to_have_text("Boundary 58 / 1200")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    expect(page.locator("#play")).to_have_text("Play")
    expect(page.locator("#pad [aria-pressed=true]")).to_have_count(0)
    if not touch:
        page.keyboard.up("ArrowLeft")
    click("reset")
    expect(at).to_have_text("Boundary 0 / 177")
    click("play")
    expect(at).not_to_have_text("Boundary 0 / 177")
    click("play")
    expect(page.locator("#play")).to_have_text("Play")
    page.locator("summary").click()
    expect(page.locator("#notices")).to_contain_text("Blood 0.0.25")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def player_clock_and_hold(browser, out):
    # Drive the packaged animation frame callback on both sides of a door.
    errors = []
    page = browser.new_page(offline=True, has_touch=True, viewport={"width": 390, "height": 540})
    page.on("pageerror", lambda ex: errors.append(str(ex)))
    page.add_init_script("""{
        performance.now = () => 100
        window.requestAnimationFrame = fn => { window.present = fn; return 1 }
        const instantiate = WebAssembly.instantiate
        WebAssembly.instantiate = async (...args) => {
            const result = await instantiate(...args)
            window.playerMemory = result.instance.exports.memory
            return result
        }
    }""")
    page.goto((out / "pocket.html").as_uri())
    expect(page.locator("main")).to_be_visible()

    def ticks(times):
        return page.evaluate("""times => times.map(ms => {
            present(ms)
            return Number(document.getElementById("at").textContent.split(" ")[1])
        })""", times)

    def press(identifier):
        page.locator("#" + identifier).evaluate("button => button.click()")

    press("play")
    assert ticks([90, 125]) == [0, 0]
    press("play")
    assert ticks([500]) == [0]
    press("play")
    # The paused interval is free. The earlier 25 ms still count.
    assert ticks([100, 108.333, 108.334]) == [0, 0, 1]
    assert ticks([208.334]) == [2]  # 100 ms earns three ticks, one presented
    press("play")
    press("play")
    assert ticks([100, 100, 100]) == [3, 4, 4]
    page.evaluate("""() => {
        document.getElementById("next").click()
        document.getElementById("play").click()
    }""")
    # Three ticks are owed. Cancel a scheduled load while its worker is
    # pending, then retry a broken read and finally drain at zero elapsed.
    page.evaluate("""() => {
        present(200)
        document.getElementById("cancel").click()
    }""")
    expect(page.locator("#notice")).to_contain_text("cancelled")
    bundle = page.locator('[id="mote-2.fwlb"]')
    original = bundle.text_content()
    bundle.evaluate("node => node.textContent = 'AAAA'")
    press("play")
    assert ticks([100]) == [40]
    expect(page.locator("#notice")).to_contain_text("damaged")
    bundle.evaluate("(node, text) => node.textContent = text", original)
    press("play")
    assert ticks([100]) == [40]
    expect(page.locator("#at")).to_have_text("Boundary 41 / 137")
    assert ticks([90, 100, 125]) == [42, 43, 43]
    press("take")
    left = page.get_by_role("button", name="Left", exact=True)
    right = page.get_by_role("button", name="Right", exact=True)
    # Keyboard and assistive activation each step once from pause.
    left.focus()
    page.keyboard.down("Enter")
    page.keyboard.down("Enter")  # Repeat while the key is held
    page.keyboard.up("Enter")
    page.keyboard.press("Space")
    right.evaluate("button => button.click()")
    expect(page.locator("#at")).to_have_text("Boundary 46 / 1200")
    expect(page.locator("#play")).to_have_text("Play")
    expect(page.locator("#pad [aria-pressed=true]")).to_have_count(0)
    page.keyboard.down("ArrowLeft")
    # The game owns the frame callback. Send real mixed input without
    # waiting for Playwright's animation-based stability check.
    left.tap(force=True)
    left.evaluate("button => button.click()")
    expect(left).to_have_attribute("aria-pressed", "true")
    assert ticks([100, 116.666, 116.667]) == [46, 46, 47]
    press("up")
    assert ticks([133.334, 150]) == [48, 49]
    expect(left).to_have_attribute("aria-pressed", "true")
    page.keyboard.up("ArrowLeft")
    expect(left).to_have_attribute("aria-pressed", "false")
    # A pointer click following a sampled press must not add a second move.
    box = left.bounding_box()
    page.mouse.move(box["x"] + box["width"]/2, box["y"] + box["height"]/2)
    page.mouse.down()
    assert ticks([166.667]) == [50]
    page.mouse.up()
    assert ticks([183.334]) == [51]
    trace = download(page, press, "trace", "mote.jsonl")
    positions = [(row["x"], row["y"]) for row in map(json.loads, trace.splitlines())]
    assert positions[43:] == [(252, 92), (250, 92), (248, 92), (250, 92), (248, 92),
                              (246, 90), (244, 90), (242, 90), (242, 90)], positions[43:]
    assert page.evaluate("""() => {
        const event = new KeyboardEvent("keydown", {code:"ArrowDown", repeat:true, cancelable:true})
        return !window.dispatchEvent(event)
    }""")
    # A new reset can start before a cancelled promise's continuation runs.
    # Keep replies pending and count workers separately from Wasm storage.
    warm, end, started, stopped = page.evaluate("""() => {
        let started = 0, stopped = 0
        window.Worker = class { postMessage() { ++started } terminate() { ++stopped } }
        function batch() {
            for (let i = 0; i < 16; ++i) {
                document.getElementById("reset").click()
                document.getElementById("cancel").click()
            }
            return playerMemory.buffer.byteLength
        }
        return [batch(), batch(), started, stopped]
    }""")
    assert warm == end and started == stopped == 32, (warm, end, started, stopped)
    expect(page.locator("#at")).to_have_text("Boundary 51 / 1200")
    assert not errors, errors
    page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proof", type=Path, help="Output of profiles/verify.py")
    parser.add_argument("--captures", type=Path, help="Existing directory for screenshots")
    args = parser.parse_args()
    out = args.proof.resolve()
    if not __debug__:
        parser.error("Run without Python optimisation to enable assertions.")
    assert (out / "trace.jsonl").is_file()
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        player_clock_and_hold(browser, out)
        for size, width, height in [("desktop", 1366, 830), ("phone", 390, 844),
                                   ("narrow", 320, 568), ("landscape", 568, 320)]:
            touch = size != "desktop"
            context = browser.new_context(offline=True, has_touch=touch, is_mobile=touch,
                                          viewport={"width": width, "height": height})
            page = context.new_page()
            page.set_default_timeout(6000)
            page.on("pageerror", lambda ex: errors.append(str(ex)))
            page.on("request", lambda req: errors.append(req.url) if req.url.startswith("http") else None)

            def click(identifier):
                control = page.locator("#" + identifier)
                control.tap() if touch else control.click()

            def capture(name, full=False):
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (size, name)
                if args.captures and (size in ("desktop", "phone") or (name == "controls" and size == "landscape")):
                    path = args.captures / f"profiles-{name}-{size}-after.png"
                    page.screenshot(path=path, full_page=full, animations="disabled")

            edited, html, reordered = studio(page, click, out, capture, touch)
            if not touch:
                compare_edit(page, out, *reordered, preset="pocket")
                compare_edit(page, out, edited, html)
            player(page, click, out, capture, touch)
            assert not errors, errors
            context.close()
            print(f"Passed offline Studio, local replacement, controls and replay at {width} × {height}", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
