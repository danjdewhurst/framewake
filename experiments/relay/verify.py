"""Check the native simulation against the shipped offline Wasm, then play."""
import ctypes as c
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

root = Path(sys.argv[1])
lib = c.CDLL(str(root / "relay.so"))
word, handle = c.c_int32, c.c_uint64
lib.relay_open.argtypes, lib.relay_open.restype = [word], handle
lib.relay_trial.argtypes, lib.relay_trial.restype = [handle, word], handle
lib.relay_drop.argtypes, lib.relay_drop.restype = [handle], None
lib.relay_seek.argtypes, lib.relay_seek.restype = [handle, word], c.c_bool
lib.relay_read.argtypes, lib.relay_read.restype = [handle, c.POINTER(word), c.c_size_t], c.c_bool
lib.relay_pump.argtypes, lib.relay_pump.restype = [handle, handle, word], word


def native(mode, trial):
    original = lib.relay_open(mode)
    player = lib.relay_trial(original, 5) if trial else original
    assert original and player
    try:
        assert lib.relay_seek(player, 0)
        out = (word * 72)()
        rows = []
        while True:
            assert lib.relay_read(player, out, 72) and not lib.blood_last_trap_code()
            assert out[0] == len(rows)
            rows.append(list(out))
            if out[0] == out[1]:
                return rows
            assert lib.relay_pump(player, 16666667, 0) >= 0
    finally:
        if trial:
            lib.relay_drop(player)
        lib.relay_drop(original)


def parity(page):
    for mode, trial in [(1, False), (2, False), (2, True)]:
        expected = native(mode, trial)
        actual = page.evaluate("""async ([mode,trial])=>{
            const data=document.querySelector('script').textContent.match(/const wasm="([^"]+)"/)[1]
            const {instance:{exports:a}}=await WebAssembly.instantiate(Uint8Array.from(atob(data),c=>c.charCodeAt(0)))
            a.__wasm_call_ctors()
            const ptr=a.blood_alloc(72*4,16)
            const src=a.relay_open(mode), id=trial?a.relay_trial(src,5):src
            function read(){
                if(!a.relay_read(id,ptr,72)) throw Error('read')
                return Array.from(new Int32Array(a.memory.buffer,ptr,72))
            }
            const rows=[]
            for(let i=read()[1];i>=0;i--) {
                if(!a.relay_seek(id,i)) throw Error('seek '+i)
                rows[i]=read()
            }
            if(trial) a.relay_drop(id)
            a.relay_drop(src)
            return rows
        }""", [mode, trial])
        assert len(expected) == len(actual)
        for i, (a, b) in enumerate(zip(expected, actual)):
            assert a == b, (mode, trial, i, a, b)
        print("mode", mode, "trial", trial, "72 words match through", len(actual)-1)


def play(page):
    page.wait_for_function("tick.textContent === 'Tick 0 / 0'")
    page.click("#run")
    page.keyboard.down("a")
    page.wait_for_function("Number(seek.max)>1")
    page.keyboard.press("Space")
    page.wait_for_function("trace.textContent.includes('Press')")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    page.keyboard.up("a")
    assert page.inner_text("#run") == "Resume"
    page.keyboard.press("p")
    page.wait_for_function("run.textContent==='Pause'")
    page.keyboard.press("p")
    saved = page.inner_text("#tick")
    page.click("#miss")
    assert page.inner_text("#tick") == "Tick 369 / 369"
    page.click("#test")
    assert "End of recorded input" in page.inner_text("#hint")
    page.click("#change")
    assert page.inner_text("#tick") == "Tick 340 / 369"
    assert "Launched" in page.inner_text("#trace")
    page.click("#discard")
    assert "Lost at sea" in page.inner_text("#hint")
    page.eval_on_selector("#seek", "s=>{s.value=325;s.dispatchEvent(new Event('input'))}")
    page.click("#fork")
    page.wait_for_function("Number(seek.max)>325")
    page.click("#discard")
    assert page.inner_text("#tick") == "Tick 325 / 369"
    page.evaluate("""()=>{
        window.testContext=view.getContext('webgl2').getExtension('WEBGL_lose_context')
        testContext.loseContext()
    }""")
    page.wait_for_function("run.disabled")
    assert page.is_disabled("#fork")
    page.evaluate("for(let i=0;i<3;i++) document.getElementById('fork').click()")
    page.evaluate("testContext.restoreContext()")
    page.wait_for_function("!run.disabled")
    assert page.inner_text("#tick") == "Tick 325 / 369"
    assert page.is_visible("#fork") and page.is_enabled("#fork")
    page.click("#discard")
    assert page.inner_text("#tick") == saved
    page.click("#reset")
    for width, height in [(1280, 720), (390, 760), (720, 360)]:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_function("view.width===view.clientWidth")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth && view.clientHeight>90")
        page.click("#miss")
        assert page.is_visible("#trace") and "Left 334 · Press 339" in page.inner_text("#trace")
        page.click("#discard")
        if width == 390:
            page.click("#run")
            button = page.locator('[data-mask="16"]')
            button.tap()
            page.wait_for_function("trace.textContent.includes('Press')")
            page.click("#reset")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    tab = browser.new_page(offline=True, has_touch=True)
    errors = []
    tab.on("pageerror", lambda exc: errors.append(str(exc)))
    tab.goto((root / "relay.html").as_uri())
    parity(tab)
    play(tab)
    # No animation callbacks between Play and Pause. A split interval
    # and an uninterrupted one must account for the same six ticks.
    for split in (False, True):
        assert tab.evaluate("""split=>{
            let now=0
            performance.now=()=>now
            reset.click()
            run.click()
            if(split) {
                now=50
                run.click()
                now=450
                run.click()
            }
            now=split?500:100
            run.click()
            return tick.textContent
        }""", split) == "Tick 6 / 6"
    # Pausing can complete playback before the next animation frame.
    # A scrub at that instant must still use the selected boundary.
    assert tab.evaluate("""()=>{
        let now=0
        performance.now=()=>now
        miss.click()
        seek.value=368
        seek.dispatchEvent(new Event('input'))
        run.click()
        now=20
        seek.value=325
        seek.dispatchEvent(new Event('input'))
        return tick.textContent
    }""") == "Tick 325 / 369"
    assert not errors, errors
    browser.close()
