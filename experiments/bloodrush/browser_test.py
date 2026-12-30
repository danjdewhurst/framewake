"""Run python3 -E browser_test.py /absolute/path/to/bloodrush.html offline."""
from pathlib import Path
import struct
import sys
import zlib

from playwright.sync_api import expect, sync_playwright


# Give the player six ticks per frame, within its eight-tick catch-up limit.
# Playwright's own actionability checks still use the browser's real clock.
CLOCK = """
let now = 0, frames = []
performance.now = () => now
window.requestAnimationFrame = callback => frames.push(callback)
window.advance = count => {
    while (count-- > 0) {
        now += 100
        for (const callback of frames.splice(0)) callback(now)
    }
}
"""


def save(page):
    with page.expect_download() as download:
        page.locator("#saveRun").tap()
    assert download.value.suggested_filename.endswith(".fwru")
    return download.value.path().read_bytes()


def choose(page, button, data):
    with page.expect_file_chooser() as opened:
        page.locator("#" + button).tap()
    opened.value.set_files({"name": "test.fwru", "mimeType": "application/octet-stream", "buffer": data})


def files(page):
    def tap(button):
        page.locator("#" + button).tap()

    def mode(expected):
        expect(page.locator("body")).to_have_attribute("data-mode", expected)

    # A host can save valid speeds in 1 cm/s increments.
    command = (0, 0, 0, 1, 863, 31)
    data = struct.pack("<4s6I6i", b"FWRU", 1, 1, 60, 0, 1, 0, *command)
    tape = data + struct.pack("<I", zlib.crc32(data))
    mode("title")
    tap("audio")
    choose(page, "openRun", tape[:-1])
    expect(page.locator("#titleNotice")).to_contain_text("Cannot open")
    mode("title")

    # A read from the title must stay cancelled after a new run starts.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function() {
            File.prototype.arrayBuffer = read
            return new Promise(resolve => { window.finishRead = async () => resolve(await read.call(this)) })
        }
    }""")
    choose(page, "openRun", tape)
    expect(page.locator("#titleNotice")).to_contain_text("Reading")
    tap("start")
    page.evaluate("advance(1)")
    page.keyboard.press("3")
    tap("pause")
    page.locator("#damage").press("ArrowRight")
    tap("recordings")
    mode("files")
    page.evaluate("finishRead()")
    original = save(page)
    assert len(original) == 32 + 6*24
    choose(page, "chooseRun", b"x"*864033)
    expect(page.locator("#fileNotice")).to_contain_text("too large")
    choose(page, "chooseRun", tape)
    expect(page.locator("#fileBack")).to_be_focused()
    expect(page.locator("#fileBack")).to_have_text("Cancel")
    assert save(page) == original
    page.keyboard.press("Escape")
    expect(page.locator("#chooseRun")).to_be_visible()
    choose(page, "chooseRun", tape[:-1])
    tap("replaceRun")
    expect(page.locator("#fileNotice")).to_contain_text("Cannot open")
    assert save(page) == original
    tap("fileBack")
    mode("pause")
    expect(page.locator("#damage")).to_have_value("26")
    expect(page.locator("#recordings")).to_be_focused()
    tap("recordings")
    choose(page, "chooseRun", tape)
    tap("replaceRun")
    mode("pause")
    expect(page.locator("#context")).to_have_text("Original / tick 1 / 0 pts")
    expect(page.locator("#speedText")).to_have_text("8.63 m/s")
    expect(page.locator("#damage")).to_have_value("31")
    tap("resume")
    page.evaluate("advance(1)")
    expect(page.locator("#gun")).to_have_text("Scatter")
    tap("pause")
    tap("recordings")
    # Reopening reset the old queued Rail selection. The new commands retain
    # the file’s exact tuning and weapon.
    assert save(page)[28:-4] == struct.pack("<6i", *command)*7


def play(page):
    def check(mode, **labels):
        actual = page.locator("body").get_attribute("data-mode")
        assert actual == mode, (actual, page.locator("body").inner_text())
        for name, expected in labels.items():
            node = page.locator("#" + name)
            assert node.is_visible(), name
            value = node.text_content()
            assert value == expected, (name, value, expected)

    def advance(frames):
        page.evaluate("n => advance(n)", frames)

    def tap(name):
        page.locator("#" + name).tap()

    page.locator("body[data-mode]:not([data-mode=boot])").wait_for(state="attached")
    check("title")
    tap("audio")
    assert page.locator("#audio").get_attribute("aria-pressed") == "false"
    tap("start")
    check("play", lane="Original", hp="100", gun="Pulse")
    tap("pause")
    expect(page.locator("#testRule")).to_be_hidden()
    tap("resume")
    tap("cycle")
    # Sample the canvas before Chrome discards the WebGL drawing buffer.
    assert page.evaluate("""() => {
        advance(1)
        const ctx = document.createElement("canvas").getContext("2d")
        ctx.drawImage(document.querySelector("#arena"), 0, 0, 32, 32)
        return new Set(new Uint32Array(ctx.getImageData(0, 0, 32, 32).data.buffer)).size > 1
    }"""), "Blank arena"
    check("play", gun="Scatter")
    page.keyboard.press("p")
    check("pause", context="Original / tick 6 / 0 pts")
    advance(10)
    tap("resume")
    page.keyboard.press("3")
    advance(1)
    check("play", gun="Rail")
    # A stuck aim key would turn the player away from the drone before the retry.
    page.keyboard.down("ArrowLeft")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    check("pause", context="Original / tick 12 / 0 pts")
    page.keyboard.press("Escape")
    check("pause", context="Original / tick 12 / 0 pts")
    advance(10)
    page.keyboard.press("p")
    advance(12)
    page.keyboard.up("ArrowLeft")
    check("play", clock="04:59", hp="100")
    assert page.locator("#lock").is_visible()
    advance(55)
    check("end", heading="Signal lost", context="Original / tick 409 / 0 pts")

    tap("recordings")
    check("files", originalLength="409 ticks")
    assert page.locator("#retryLength").is_hidden()
    ended = save(page)
    tap("fileBack")
    check("end", heading="Signal lost")
    tap("testRule")
    page.locator("#sourceRun").press("ArrowDown")
    expect(page.locator("#sourceRun")).to_have_value("0")
    expect(page.locator("#sourceRun option[value='1']")).to_have_js_property("disabled", True)
    expect(page.locator("#startTick")).to_have_value("0")
    tap("runTest")
    expect(page.locator("#pair")).to_have_text("Original / Trial")
    tap("dismiss")
    tap("ruleBack")
    check("end", heading="Signal lost")
    tap("rewind")
    check("scrub", boundary="Tick 409 / 409 · 0 HP")
    assert page.locator("#take").is_disabled()
    advance(10)
    check("scrub", boundary="Tick 229 / 409 · 50 HP", review="Play")
    tap("take")
    check("play", lane="Take 02", gun="Rail", hp="50")
    tap("trigger")
    advance(30)
    check("play", hp="50", score="000100")
    tap("pause")
    retry = "Take 02 / tick 409 / 100 pts"
    check("pause", context=retry)

    tap("recordings")
    check("files", originalLength="409 ticks", retryLength="409 ticks")
    pair = save(page)
    page.reload()
    expect(page.locator("#openRun")).to_be_visible()
    tap("audio")
    choose(page, "openRun", pair)
    expect(page.locator("#resume")).to_be_visible()
    check("pause", context=retry)
    tap("recordings")
    assert save(page) == pair
    tap("fileBack")
    tap("watch")
    check("watch", lane="Original", boundary="Tick 0 / 409 · 100 HP")
    assert page.locator("#take").is_hidden()
    advance(68)
    check("watch", boundary="Tick 408 / 409 · 25 HP", score="000000")
    advance(1)
    check("watch", boundary="Tick 409 / 409 · 0 HP", score="000000", review="Replay")
    tap("back")
    check("pause", context=retry)
    tap("resume")
    check("play", lane="Take 02", hp="50", score="000100")
    tap("pause")
    tap("recordings")
    page.set_viewport_size({"width": 640, "height": 320})
    choose(page, "chooseRun", ended)
    # On short screens, show a failed backup before the user can replace both runs.
    expect(page.locator("#replaceRun")).to_be_visible()
    page.evaluate("""() => {
        const create = URL.createObjectURL
        URL.createObjectURL = () => {
            URL.createObjectURL = create
            throw Error("cannot create download")
        }
    }""")
    tap("saveRun")
    expect(page.locator("#fileNotice")).to_contain_text("Could not download")
    expect(page.locator("#fileNotice")).to_be_in_viewport(ratio=0.99)
    assert save(page) == pair
    expect(page.locator("#fileNotice")).to_be_in_viewport(ratio=0.99)
    tap("replaceRun")
    check("end", heading="Signal lost", context="Original / tick 409 / 0 pts")


def paired_tape(original, retry):
    header = struct.pack("<4s6I", b"FWRU", 1, 1, 60, 1, len(original), len(retry))
    data = header + b"".join(struct.pack("<6i", *cmd) for cmd in original + retry)
    return data + struct.pack("<I", zlib.crc32(data))


def compare(page):
    def box(name):
        return page.locator("#" + name)

    def load(original, retry, first=False):
        tape = paired_tape(original, retry)
        if first:
            choose(page, "openRun", tape)
        else:
            box("recordings").tap()
            choose(page, "chooseRun", tape)
            box("replaceRun").tap()
        expect(box("compare")).to_be_visible()
        box("compare").tap()
        expect(box("diffHeading")).to_be_focused()
        return tape

    def check(boundary, lane, hp, points, *, end=False):
        expect(box("which")).to_have_text(lane)
        expect(box("boundary")).to_have_text(f"Boundary {boundary} · {hp} HP")
        expect(box("score")).to_have_text(f"{points:06}")
        expect(box("take")).to_be_hidden()
        expect(box("review")).to_have_text("Replay" if end else "Play")

    idle = (0, 0, 0, 0, 850, 25)
    rail = (0, 0, 0, 2, 850, 25)
    shot = (32, 0, 0, 2, 850, 25)
    tape = load([idle] * 409, [idle] * 229 + [shot] + [rail] * 179, first=True)
    expect(box("scope")).to_have_text("Compared boundaries 0–409. 180 states differ.")
    expect(box("tail")).to_be_hidden()
    for event, at, text in (("input", "Tick 229", "Buttons · Weapon"),
                            ("world", "Boundary 230", "Last difference at 409"),
                            ("score", "Boundary 230", "0 → 100 pts"),
                            ("health", "Boundary 313", "25 → 50 HP")):
        row = box(event + "Change")
        expect(row.locator("b")).to_have_text(at)
        expect(row.locator("span")).to_have_text(text)
    box("inputChange").tap()
    check(229, "Original", 50, 0)
    box("switchLane").press("Enter")
    check(229, "Take 02", 50, 0)
    box("seek").press("ArrowRight")
    check(230, "Take 02", 50, 100)
    box("switchLane").tap()
    check(230, "Original", 50, 0)
    page.keyboard.press("Escape")
    expect(box("inputChange")).to_be_focused()

    page.set_viewport_size({"width": 320, "height": 480})
    box("healthChange").tap()
    check(313, "Original", 25, 0)
    box("review").tap()
    page.evaluate("advance(1)")
    box("switchLane").tap()
    page.evaluate("advance(2)")
    check(319, "Take 02", 50, 100)
    box("seek").press("End")
    box("switchLane").tap()
    check(409, "Original", 0, 0, end=True)
    box("back").tap()
    expect(box("healthChange")).to_be_focused()
    page.keyboard.press("Escape")
    expect(box("compare")).to_be_focused()
    expect(box("context")).to_have_text("Take 02 / tick 409 / 100 pts")
    box("recordings").tap()
    assert save(page) == tape
    box("fileBack").tap()

    # Moving between recorded states must not replace pending live settings.
    box("speed").press("ArrowRight")
    box("damage").press("ArrowLeft")
    box("compare").tap()
    box("worldChange").tap()
    check(230, "Original", 50, 0)
    box("switchLane").tap()
    check(230, "Take 02", 50, 100)
    box("back").tap()
    box("dismiss").tap()
    expect(box("speed")).to_have_value("900")
    expect(box("damage")).to_have_value("24")
    box("resume").tap()
    page.evaluate("advance(1)")
    box("pause").tap()
    box("recordings").tap()
    resumed = save(page)
    assert resumed[28:len(tape)-4] == tape[28:-4]
    assert resumed[len(tape)-4:-4] == struct.pack("<6i", 0, 0, 0, 2, 900, 24) * 6
    box("fileBack").tap()

    # A changed control can be clamped away. Unknown tails must not
    # contribute values or extend the paired slider.
    page.set_viewport_size({"width": 640, "height": 320})
    load([(0, 0, 15000, 0, 850, 25)], [(0, 0, 15001, 0, 850, 25), shot])
    expect(box("scope")).to_contain_text("identical states")
    expect(box("events").locator("button")).to_have_count(1)
    expect(box("tail")).to_contain_text("Unknown after 1. Take 02 has 1 extra tick.")
    box("inputChange").tap()
    expect(box("seek")).to_have_attribute("max", "1")
    box("seek").press("End")
    box("switchLane").tap()
    check(1, "Take 02", 100, 0, end=True)
    box("back").tap()
    box("dismiss").tap()
    load([idle], [])
    expect(box("scope")).to_contain_text("no ticks to compare")
    expect(box("tail")).to_contain_text("Unknown after 0. Original has 1 extra tick.")
    expect(box("events")).to_be_empty()
    box("dismiss").tap()
    load([idle], [idle])
    expect(box("scope")).to_contain_text("Inputs and states match.")
    expect(box("tail")).to_be_hidden()
    expect(box("events")).to_be_empty()


def rules(page):
    def box(name):
        return page.locator("#" + name)

    idle = (0, 0, 0, 0, 850, 25)
    rail = (0, 0, 0, 2, 850, 25)
    shot = (32, 0, 0, 2, 850, 25)
    source = [idle] * 229 + [shot] + [rail] * 180
    tape = paired_tape([idle] * 409, source)
    choose(page, "openRun", tape)
    expect(box("damage")).to_be_visible()
    box("damage").press("ArrowLeft")
    expect(box("damage")).to_have_value("24")
    box("testRule").tap()
    expect(box("ruleHeading")).to_be_focused()
    expect(box("startTick")).to_have_value("229")
    expect(box("recorded")).to_contain_text("25 damage")
    expect(box("sourceRun")).to_have_value("1")
    for name, invalid, valid in (("startTick", "410", "229"), ("newValue", "10.5", "10")):
        box(name).fill(invalid)
        box("runTest").tap()
        expect(box("ruleEditor")).to_be_visible()
        box(name).fill(valid)
    box("newValue").press("Enter")
    expect(box("pair")).to_have_text("Take 02 / Trial")
    expect(box("scope")).to_contain_text("10 damage from tick 229. Compared boundaries 0–409. 180 states differ.")
    expect(box("inputChange").locator("span")).to_have_text("Damage")
    expect(box("tail")).to_contain_text("Take 02 has 1 extra tick.")
    box("healthChange").tap()
    expect(box("which")).to_have_text("Take 02")
    expect(box("boundary")).to_have_text("Boundary 313 · 50 HP")
    box("switchLane").tap()
    expect(box("which")).to_have_text("Trial")
    expect(box("boundary")).to_have_text("Boundary 313 · 25 HP")
    expect(box("take")).to_be_hidden()
    box("review").tap()
    page.evaluate("advance(16)")
    expect(box("boundary")).to_have_text("Boundary 409 · 0 HP")
    page.keyboard.press("Escape")
    expect(box("healthChange")).to_be_focused()

    with page.expect_download() as downloaded:
        box("saveTrial").tap()
    saved = downloaded.value.path().read_bytes()
    changed = [cmd[:-1] + (10,) for cmd in source[229:409]]
    assert saved == paired_tape(source, source[:229] + changed)
    box("dismiss").tap()
    expect(box("runTest")).to_be_focused()

    page.set_viewport_size({"width": 640, "height": 320})
    box("startTick").fill("409")
    box("sourceRun").select_option("0")
    expect(box("recorded")).to_contain_text("0 to 408")
    box("runTest").tap()
    expect(box("startTick")).to_be_focused()
    box("startTick").fill("0")
    box("rule").select_option("0")
    expect(box("recorded")).to_contain_text("850 cm/s")
    box("newValue").fill("871")
    box("runTest").tap()
    expect(box("pair")).to_have_text("Original / Trial")
    expect(box("inputChange").locator("span")).to_have_text("Speed")
    box("saveTrial").tap()
    expect(box("trialNotice")).to_be_in_viewport(ratio=0.99)
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(box("testRule")).to_be_focused()
    expect(box("damage")).to_have_value("24")
    box("recordings").tap()
    assert save(page) == tape
    choose(page, "chooseRun", saved)
    box("replaceRun").tap()
    expect(box("heading")).to_have_text("Signal lost")
    box("testRule").tap()
    expect(box("recorded")).to_contain_text("10 damage")
    # Setting the existing damage still lets us inspect both recordings.
    box("runTest").tap()
    expect(box("scope")).to_contain_text("Inputs and states match.")
    box("inspectMatch").tap()
    expect(box("boundary")).to_contain_text("Boundary 229")
    expect(box("which")).to_have_text("Take 02")
    box("switchLane").tap()
    expect(box("boundary")).to_contain_text("Boundary 229")
    expect(box("which")).to_have_text("Trial")
    box("back").tap()
    expect(box("inspectMatch")).to_be_focused()
    box("dismiss").tap()
    box("newValue").fill("25")
    box("runTest").tap()
    expect(box("trialNotice")).to_be_empty()
    expect(box("scoreChange").locator("span")).to_have_text("0 → 100 pts")
    box("dismiss").tap()
    box("ruleBack").tap()
    expect(box("heading")).to_have_text("Signal lost")


def recover(page):
    def interrupt():
        page.evaluate("""() => {
            const gl = document.querySelector("#arena").getContext("webgl2")
            window.device = gl.getExtension("WEBGL_lose_context")
            device.loseContext()
        }""")
        expect(page.locator("#status")).to_be_visible()

    def restore():
        page.evaluate("device.restoreContext()")
        expect(page.locator("#status")).to_be_hidden()

    def try_while_lost(button):
        control = page.locator("#" + button)
        control.focus()
        interrupt()
        expect(control).to_be_disabled()
        page.keyboard.press("Enter")
        page.evaluate("advance(60)")
        restore()
        expect(control).to_be_enabled()
        page.evaluate("advance(1)")

    # Lose the device with a live score. Verify that the replacement device
    # redraws this paused boundary and leaves the recording available.
    page.locator("#start").click()
    page.keyboard.press("3")
    page.mouse.down()
    page.evaluate("advance(1)")
    page.mouse.up()
    expect(page.locator("#score")).to_have_text("000100")
    interrupt()
    expect(page.locator("#context")).to_have_text("Original / tick 6 / 100 pts")
    expect(page.locator("#compare")).to_be_hidden()
    restore()
    page.evaluate("advance(60)")
    expect(page.locator("body")).to_have_attribute("data-mode", "pause")
    page.locator("#rewind").click()
    expect(page.locator("#boundary")).to_have_text("Tick 6 / 6 · 100 HP")
    expect(page.locator("#score")).to_have_text("000100")

    # Take a different route, then lose the context with the destructive
    # restart button focused. Enter must not discard either recording.
    page.locator("#seek").press("Home")
    page.locator("#take").click()
    page.evaluate("advance(1)")
    page.keyboard.press("p")
    expect(page.locator("#context")).to_have_text("Take 02 / tick 6 / 0 pts")
    page.locator("#restart").click()
    try_while_lost("restart")
    page.keyboard.press("Escape")
    expect(page.locator("#context")).to_have_text("Take 02 / tick 6 / 0 pts")
    # Neither entering replay nor resuming it should consume the time the
    # device was unavailable. Use the keyboard on a previously focused button.
    try_while_lost("compare")
    page.locator("#compare").click()
    page.locator("#scoreChange").click()
    try_while_lost("switchLane")
    expect(page.locator("#which")).to_have_text("Original")
    expect(page.locator("#score")).to_have_text("000100")
    page.locator("#switchLane").click()
    expect(page.locator("#which")).to_have_text("Take 02")
    expect(page.locator("#score")).to_have_text("000000")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(page.locator("#context")).to_have_text("Take 02 / tick 6 / 0 pts")
    try_while_lost("testRule")
    page.locator("#testRule").click()
    try_while_lost("runTest")
    page.locator("#runTest").click()
    try_while_lost("saveTrial")
    page.locator("#inputChange").click()
    page.locator("#switchLane").click()
    try_while_lost("switchLane")
    expect(page.locator("#which")).to_have_text("Trial")
    for _ in range(3):
        page.keyboard.press("Escape")
    expect(page.locator("#context")).to_have_text("Take 02 / tick 6 / 0 pts")
    try_while_lost("recordings")
    page.locator("#recordings").click()
    try_while_lost("chooseRun")
    page.locator("#fileBack").click()
    try_while_lost("watch")
    expect(page.locator("body")).to_have_attribute("data-mode", "pause")
    page.locator("#watch").click()
    try_while_lost("review")
    expect(page.locator("#boundary")).to_have_text("Tick 0 / 6 · 100 HP")
    expect(page.locator("#review")).to_have_text("Play")
    page.locator("#review").click()
    page.evaluate("advance(1)")
    expect(page.locator("#boundary")).to_have_text("Tick 6 / 6 · 100 HP")
    expect(page.locator("#score")).to_have_text("000100")


if not __debug__:
    raise SystemExit("Assertions must be enabled")
url = Path(sys.argv[1]).as_uri()
coated = "--coated" in sys.argv[2:]
if coated:
    url += "?lighting=coated"
with sync_playwright() as playwright:
    options = ["--use-angle=swiftshader"] if "--swiftshader" in sys.argv[2:] else []
    browser = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True, args=options)
    for check, width, height, sandbox in (
        (files, 740, 360, False), (play, 390, 844, False), (compare, 390, 844, False),
        (rules, 390, 844, False), (rules, 390, 844, True), (recover, 1280, 720, False),
    ):
        page = browser.new_page(offline=True, has_touch=check is not recover, reduced_motion="no-preference",
                                viewport={"width": width, "height": height})
        page.set_default_timeout(10000)
        errors, requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on("request", lambda request: requests.append(request.url))
        page.add_init_script(CLOCK)
        # Check the display preference at startup and after context recovery.
        page.add_init_script("""{
            const gl = WebGL2RenderingContext.prototype, original = gl.shaderSource
            window.finishes = []
            gl.shaderSource = function(shader, source) {
                if (source.includes("#define RUSH_SCENE") && source.includes("void main()") &&
                    this.getShaderParameter(shader, this.SHADER_TYPE) === this.FRAGMENT_SHADER)
                    finishes.push(source.includes("#define RUSH_COATED"))
                return original.call(this, shader, source)
            }
        }""")
        target = url
        if sandbox:
            # Apply the hosted player's restrictions to the same offline bytes.
            target = "https://framewake.test/bloodrush.html" + ("?lighting=coated" if coated else "")
            page.route(target, lambda route: route.fulfill(
                path=sys.argv[1], content_type="text/html",
                headers={"Content-Security-Policy": "sandbox allow-scripts allow-downloads allow-modals allow-pointer-lock"}))
        page.goto(target)
        try:
            check(page)
        except Exception:
            print(page.locator("body").inner_text(), errors, requests, file=sys.stderr)
            raise
        finishes = page.evaluate("window.finishes")
        assert len(finishes) >= (2 if check is recover else 1) and all(f == coated for f in finishes), finishes
        assert not errors, errors
        assert requests == ([target, target] if check is play else [target]), requests
        print("Chrome", browser.version, "sandbox" if sandbox else "offline", check.__name__, "passed")
        page.close()
    browser.close()
