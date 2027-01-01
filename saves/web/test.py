"""Exercise the real Blood module and browser storage on a disconnected file page."""

import base64
import zlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


def legacy(oil):
    # Independent first-edition fixture. An odd number of half measures
    # cannot be converted without loss, even with a valid checksum.
    data = b"FWPS" + (1).to_bytes(8, "little") + b"LAMP" + bytes([1, 1, 10, 1, 1, oil])
    return (data + zlib.crc32(data).to_bytes(4, "little")).hex()


def verify(page, html):
    page.goto(html.as_uri())
    check = page.evaluate
    assert check("statusOfGame()") == 0
    assert not check("progress.load('empty')")
    assert check("""['', '1', 'A', '../other', 'a'.repeat(33), null].every(
        name => !progress.save(name) && !progress.load(name))""")
    assert check("localStorage.length") == 0
    check("localStorage.setItem('controls', 'left')")
    assert check("progress.create('start')")
    assert check("play(); progress.save('level_1-a')")
    assert check("statusOfGame()") == 1
    page.reload()
    assert check("statusOfGame()") == 0
    assert check("progress.load('level_1-a')")
    assert check("statusOfGame()") == 1
    assert check("progress.load('start')")
    assert check("statusOfGame()") == 0

    # A failed second read must not leave staged bytes for another slot.
    assert not check("""const get = Storage.prototype.getItem
        Storage.prototype.getItem = function (key) {
            if (key.endsWith('.1')) throw new DOMException('disabled', 'SecurityError')
            return get.call(this, key)
        }
        const ok = progress.load('level_1-a')
        Storage.prototype.getItem = get
        ok""")
    assert check("progress.load('start') && statusOfGame() === 0")

    # A failed write must leave the first generation intact, even across reload.
    assert not check("""play(); play();
        Storage.prototype.setItem = () => {throw new DOMException('full', 'QuotaExceededError')}
        progress.save('level_1-a')""")
    assert check("statusOfGame()") == 2
    page.reload()
    assert check("progress.load('level_1-a') && statusOfGame() === 1")
    first = check("Object.keys(localStorage).find(k => k.includes('level_1-a'))")
    assert check("play(); progress.save('level_1-a')")
    second = check("first => Object.keys(localStorage).find(k => k.includes('level_1-a') && k !== first)", first)
    assert second
    page.reload()
    assert check("progress.load('level_1-a') && statusOfGame() === 2")
    assert not check("progress.create('level_1-a')")
    page.reload()
    assert check("progress.load('level_1-a') === 'loaded' && statusOfGame() === 2")
    for bad in ["00", "", "1", "zz", "00" * 129]:
        check("([k,v]) => localStorage.setItem(k,v)", [second, bad])
        assert check("progress.load('start') && progress.load('level_1-a') === 'recovered' && statusOfGame() === 1")
    check("k => localStorage.setItem(k, '00')", first)
    assert not check("play(); progress.load('level_1-a')")
    assert check("statusOfGame()") == 2
    assert not check("progress.save('level_1-a')")
    put_old = "value => localStorage.setItem('framewake.progress.old.0', value)"
    check(put_old, legacy(5))
    assert not check("progress.load('old')")
    assert check("statusOfGame()") == 2
    assert not check("progress.save('old')")
    assert check("localStorage.getItem('framewake.progress.old.0')") == legacy(5)
    check(put_old, legacy(6))
    assert check("progress.load('old') && statusOfGame() === 1")
    assert check("play(); statusOfGame() === 2 && progress.save('old')")
    assert check("localStorage.getItem('framewake.progress.old.0')") == legacy(6)
    assert check("localStorage.getItem('controls')") == "left"
    check("""Object.defineProperty(window, 'localStorage', {
        get() { throw new DOMException('disabled', 'SecurityError') }
    })""")
    assert not check("progress.load('start')")
    assert not check("progress.save('start')")
    assert check("statusOfGame()") == 2
    check("closeGame()")


if __name__ == "__main__":
    wasm = base64.b64encode(Path(sys.argv[1]).read_bytes()).decode("ascii")
    adapter = Path(__file__).with_name("slots.mjs").read_text()
    with TemporaryDirectory() as directory, sync_playwright() as playwright:
        html = Path(directory) / "offline.html"
        html.write_text(f"""<!doctype html><script type="module">
            {adapter}
            const bytes = Uint8Array.from(atob("{wasm}"), c => c.charCodeAt(0))
            const api = new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports
            api.__wasm_call_ctors()
            const session = api.slot_reset()
            if (!session) throw Error("Cannot start game")
            window.progress = slots(api, session)
            window.play = () => api.slot_play(session)
            window.statusOfGame = () => api.slot_status(session)
            window.closeGame = () => api.slot_drop_session(session)
        </script>""")
        chrome = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        try:
            verify(chrome.new_page(offline=True), html)
            print(f"Chrome {chrome.version} offline save, reload and recovery passed")
        finally:
            chrome.close()
