"""Compare native play to offline Wasm and exercise a complete authoring round trip."""
import ctypes as c
from pathlib import Path
import struct
import subprocess
import sys

from playwright.sync_api import sync_playwright

root = Path(sys.argv[1])
word, handle = c.c_int32, c.c_uint64
lib = c.CDLL(str(root / "studio.so"))
lib.studio_open.argtypes, lib.studio_open.restype = [c.POINTER(word), c.c_size_t, c.c_bool], handle
lib.relay_read.argtypes, lib.relay_read.restype = [handle, c.POINTER(word), c.c_size_t], c.c_bool
lib.relay_seek.argtypes, lib.relay_seek.restype = [handle, word], c.c_bool
lib.relay_drop.argtypes, lib.relay_drop.restype = [handle], None
lib.relay_pump.argtypes, lib.relay_pump.restype = [handle, handle, word], word


def native(track):
    data = (word * len(track))(*track)
    player = lib.studio_open(data, len(track), False)
    assert player
    rows = []
    try:
        assert lib.relay_seek(player, 0)
        row = (word*72)()
        while True:
            assert lib.relay_read(player, row, 72) and not lib.blood_last_trap_code()
            assert row[0] == len(rows)
            rows.append(list(row))
            if row[0] == row[1]:
                return rows
            assert lib.relay_pump(player, 16666667, 0) >= 0
    finally:
        lib.relay_drop(player)


def parity(page, file):
    data = struct.unpack("<%di" % (file.stat().st_size//4), file.read_bytes())
    magic, n, m, _ = data[:4]
    assert magic == 0x31455746 and n+m+4 == len(data)
    evidence = file.with_suffix(".sobs")
    subprocess.run([root/"studio-evidence", "capture", file, evidence], check=True, timeout=20)
    saved = evidence.read_bytes()
    offset = 80 + file.stat().st_size
    for track in (data[4:4+n], data[4+n:]):
        if not track:
            continue
        expected = native(track)
        rows = page.evaluate("""async data=>{
            const source=Array.from(document.scripts).find(s=>s.textContent.includes('const wasm='))
            const encoded=source.textContent.match(/const wasm="([^"]+)"/)[1]
            const {instance:{exports:a}}=await WebAssembly.instantiate(Uint8Array.from(atob(encoded),c=>c.charCodeAt(0)))
            a.__wasm_call_ctors()
            const ptr=a.blood_alloc(4*Math.max(data.length,72),16)
            new Int32Array(a.memory.buffer,ptr,data.length).set(data)
            const id=a.studio_open(ptr,data.length,0), result=[]
            for(let i=data[12];i>=0;i--) {
                if(!a.relay_seek(id,i)||!a.relay_read(id,ptr,72)) throw Error('seek '+i)
                result[i]=Array.from(new Int32Array(a.memory.buffer,ptr,72))
            }
            a.relay_drop(id)
            return result
        }""", track)
        assert len(rows) == len(expected)
        for i, (a, b) in enumerate(zip(rows, expected)):
            assert a == b == list(struct.unpack_from("<72i", saved, offset)), (file.name, i, a, b)
            offset += 72*4
        print(file.name, "matched 72 words at 0 through", len(rows)-1)
    assert offset == len(saved)-4


def save(page, name):
    with page.expect_download() as event:
        page.click("#save")
    target = root / (name+".fws")
    event.value.save_as(target)
    return target


def upload(page, target, file):
    page.locator(target).set_input_files(file)
    page.wait_for_function("!document.querySelector('main').inert")


def exported(page, project):
    import json
    import re

    with page.expect_download() as event:
        page.click("#export")
    output = root/"relay.html"
    event.value.save_as(output)
    document = output.read_text()
    # Only the selected trial design and pack should ship. Omit every
    # recorded input and both cursor positions.
    level = json.loads(re.search(r"const level=new Int32Array\((\[.*?\])\)", document).group(1))
    data = struct.unpack("<%di" % (project.stat().st_size//4),project.read_bytes())
    start = 4+data[1]
    expected = list(data[start:start+14+data[start+11]])
    expected[12:14] = [0,0]
    assert expected == level
    assert "Level inspector" not in document
    game = page.context.new_page()
    game.set_default_timeout(8000)
    errors = []
    game.on("pageerror", lambda exc: errors.append(str(exc)))
    game.goto(output.as_uri())
    game.wait_for_function("score.textContent.includes('0/2')")
    game.click("#run")
    game.keyboard.down("w")
    game.wait_for_function("!score.textContent.includes('0.0 s')")
    game.keyboard.press("Space")
    game.evaluate("window.dispatchEvent(new Event('blur'))")
    game.keyboard.up("w")
    assert game.inner_text("#run") == "Resume"
    game.click("#restart")
    assert game.inner_text("#run") == "Play" and "0.0 s" in game.inner_text("#score")
    game.close()
    page.bring_to_front()
    assert not errors, errors
    assert save(page,"after-export").read_bytes() == project.read_bytes()


def complete_game(page):
    # Advance the browser clock by at most eight ticks between frames.
    # Deliver the winning route as actual key events to the exported host.
    with page.expect_download() as event:
        page.click("#export")
    output = root/"station.html"
    event.value.save_as(output)
    game = page.context.new_page()
    game.set_default_timeout(8000)
    errors = []
    game.on("pageerror", lambda exc: errors.append(str(exc)))
    game.add_init_script("""window.now=0
        performance.now=()=>window.now
        window.requestAnimationFrame=f=>{window.stepFrame=f;return 1}
    """)
    game.goto(output.as_uri())
    game.wait_for_function("!!window.stepFrame && score.textContent.includes('0/2')")
    game.evaluate("""()=>{
        document.getElementById('run').click()
        let t=0
        function key(code,on){document.dispatchEvent(new KeyboardEvent(on?'keydown':'keyup',{code}))}
        for(const [code,end] of [['KeyA',20],['KeyW',50],['KeyD',70],['',100],['KeyW',250],
            ['KeyD',270],['KeyA',290],['KeyW',325],['KeyW',411]]) {
            if(code) key(code,true)
            if(t===325){key('Space',true); key('Space',false)}
            while(t<end){
                t=Math.min(t+8,end)
                window.now=Math.ceil(t*1e9/60)/1e6
                window.stepFrame()
            }
            if(code) key(code,false)
        }
    }""")
    assert "Signal restored" in game.inner_text("#notice")
    assert "2/2 relays" in game.inner_text("#score")
    game.close()
    page.bring_to_front()
    assert not errors, errors


def stalled(page):
    game = page.context.new_page()
    game.add_init_script("window.now=0;performance.now=()=>window.now")
    game.goto(page.url)
    game.wait_for_function("cursor.textContent==='Tick 350 / 369'")
    game.evaluate("""()=>{
        document.getElementById('play').click()
        document.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyW'}))
        window.now=500
        document.getElementById('run').click()
    }""")
    assert game.inner_text("#cursor") == "Tick 30 / 30"
    game.click("#prev")
    game.click("#keep")
    data = save(game, "stall").read_bytes()
    assert struct.unpack("<32i",data[64:]) == (30,29)+(4,)*30
    game.close()
    page.bring_to_front()


def overview(page):
    page.select_option("#focus","all")
    page.uncheck("#boxes")
    before = page.evaluate("counts.slice()")
    page.check("#boxes")
    after = page.evaluate("counts.slice()")
    # Each of nine boxes emits twelve rectangular beams.
    assert [a-b for a,b in zip(after,before)] == [9*12*18]*2, (before,after)
    page.uncheck("#boxes")
    page.select_option("#focus","follow")


def edit(page):
    page.wait_for_function("cursor.textContent==='Tick 350 / 369'")
    stalled(page)
    complete_game(page)
    overview(page)
    initial = save(page, "example")
    parity(page, initial)
    # Refuse only the second pane after the first staged a replacement.
    page.evaluate("""() => {
        const [left,right]=document.querySelectorAll("canvas")
        const gl=right.getContext("webgl2")
        window.textureBefore=left.getContext("webgl2").getParameter(gl.TEXTURE_BINDING_2D)
        gl.createTexture=()=>{
            delete gl.createTexture
            window.staged=left.framewakeMemory().textureBytes
            return null
        }
    }""")
    page.click("#sample")
    assert "Cannot allocate deck texture" in page.inner_text("#notice")
    assert page.evaluate("""() => {
        const left=document.querySelector("canvas"), gl=left.getContext("webgl2")
        return staged===8192 && left.framewakeMemory().textureBytes===4096 &&
            gl.getParameter(gl.TEXTURE_BINDING_2D)===textureBefore
    }""")
    assert save(page,"rollback").read_bytes() == initial.read_bytes()
    short = root / "short.fws"
    values = list(struct.unpack("<770i",initial.read_bytes()))
    values[2] -= 1
    values[4+values[1]+12] -= 1
    short.write_bytes(struct.pack("<769i",*values[:-1]))
    upload(page,"#upload",short)
    assert "Invalid project" in page.inner_text("#notice")
    assert save(page,"intact").read_bytes() == initial.read_bytes()
    page.locator("#changes button").nth(0).click()
    assert "Grace left 3" in page.inner_text("#left")
    assert "Grace left 5" in page.inner_text("#right")
    page.locator("#changes button").nth(1).click()
    assert "Jump missed" in page.inner_text("#left")
    assert "Launched" in page.inner_text("#right")
    page.click("#discard")
    assert page.inner_text("#cursor") == "Tick 350 / 369"
    assert page.locator("#right").is_hidden()
    page.fill("#x", "5")
    page.click("#apply")
    assert page.inner_text("#changes button span").strip() == "0"
    page.click("#discard")
    assert page.input_value("#x") == "0"
    page.fill("#dz", "-1799")
    page.click("#apply")
    assert "Check the deck" in page.inner_text("#notice")
    assert page.inner_text("#cursor") == "Tick 350 / 369"
    page.click("#discard")
    upload(page,"#pack",root / "original.pack")
    page.click("#apply")
    assert page.inner_text("#cursor") == "Tick 249 / 249"
    assert "120 unpaired" in page.inner_text("#notice")
    overview(page)
    page.select_option("#focus", "deck")
    page.check("#boxes")
    page.click("#prev")
    project = save(page, "parcel")
    parity(page, project)
    exported(page, project)
    page.click("#sample")
    upload(page,"#upload",project)
    assert page.inner_text("#cursor") == "Tick 248 / 249"
    assert save(page, "reopened").read_bytes() == project.read_bytes()
    damaged = root / "damaged.fws"
    data = bytearray(project.read_bytes())
    data[-4:] = b'\xff'*4
    damaged.write_bytes(data)
    upload(page, "#upload", damaged)
    assert "Invalid project" in page.inner_text("#notice")
    assert save(page,"rejected").read_bytes() == project.read_bytes()
    upload(page,"#pack",damaged)
    assert "valid converted" in page.inner_text("#notice")
    assert save(page,"still").read_bytes() == project.read_bytes()
    page.evaluate("""()=>{
        const canvas=document.querySelector('#right canvas')
        window.oldMemory=canvas.framewakeMemory
        window.loss=canvas.getContext('webgl2').getExtension('WEBGL_lose_context')
        loss.loseContext()
    }""")
    page.wait_for_function("run.disabled")
    assert page.evaluate("oldMemory().lost && oldMemory().textureBytes===0")
    page.evaluate("loss.restoreContext()")
    page.wait_for_function("!run.disabled")
    assert page.evaluate("""oldMemory().disposed && [...document.querySelectorAll('canvas')].every(c=>{
        const memory=c.framewakeMemory()
        return memory.textureBytes===4096 && memory.pixelLimit===3840*2160 &&
            memory.drawingPixels<=memory.pixelLimit
    })""")
    assert save(page,"restored").read_bytes() == project.read_bytes()
    page.click("#discard")
    assert page.inner_text("#cursor") == "Tick 350 / 369"
    upload(page,"#upload",project)
    page.click("#keep")
    assert page.locator("#right").is_hidden()
    assert page.inner_text("#cursor") == "Tick 248 / 249"
    page.click("#run")
    page.wait_for_function("cursor.textContent==='Tick 249 / 249' && run.textContent==='Replay'")
    page.click("#sample")
    # Place a Blender pack flush with the bridge. A changed arrow must
    # leave all observations intact. A higher collision surface must not.
    upload(page, "#pack", root / "original.pack")
    page.fill("#dz","-1690")
    page.click("#apply")
    page.click("#keep")
    upload(page, "#pack", root / "visual.pack")
    page.click("#apply")
    assert page.locator("#changes button:disabled").count() == 4
    page.click("#discard")
    upload(page, "#pack", root / "trial.pack")
    page.click("#apply")
    assert not page.locator("#changes button").nth(1).is_disabled()
    page.click("#sample")
    page.click("#run")
    page.wait_for_function("cursor.textContent==='Tick 369 / 369' && run.textContent==='Replay'")
    assert "Fell" in page.inner_text("#left") and "Airborne" in page.inner_text("#right")


def play(page):
    page.click("#play")
    page.keyboard.down("w")
    page.wait_for_function("Number(scrub.max)>2")
    page.keyboard.press("Space")
    page.wait_for_function("Number(scrub.max)>8")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    page.keyboard.up("w")
    assert page.inner_text("#run") == "Resume"
    page.keyboard.press("p")
    page.wait_for_function("run.textContent==='Pause'")
    page.keyboard.press("p")
    page.click("#keep")
    run = save(page, "practice")
    parity(page,run)
    assert 16 in [m&16 for m in struct.unpack("<%di" % (run.stat().st_size//4),run.read_bytes())[18:]]
    for width,height in [(1280,720),(390,844),(720,360)]:
        page.set_viewport_size({"width":width,"height":height})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if width==390:
            page.click("#play")
            page.locator("[data-key='16']").tap()
            page.wait_for_function("Number(scrub.max)>5")
            page.click("#run")
            page.click("#discard")
            assert save(page, "back").read_bytes()==run.read_bytes()


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_context(offline=True, has_touch=True).new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.add_init_script("""window.counts=[]
        const gl=WebGL2RenderingContext.prototype, draw=gl.drawArrays
        gl.drawArrays=function(mode,start,count){
            if(count>3) counts[this.canvas.parentElement.id==='left'?0:1]=count
            return draw.call(this,mode,start,count)
        }""")
    page.goto((root/"studio3d.html").as_uri())
    art = Path(__file__).resolve().parent.parent / "gantryart"
    page.evaluate((art/"viewer_test.js").read_text(), (art/"viewer.mjs").read_text())
    edit(page)
    play(page)
    assert not errors, errors
    browser.close()
