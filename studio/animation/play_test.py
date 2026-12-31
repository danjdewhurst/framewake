"""Test the self-contained page with synthetic input and no network."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

OUTPUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
URL = Path("target/animation.html").resolve().as_uri()


def save(page, label, selector=None):
    if OUTPUT:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        page.mouse.move(0, 0)
        page.evaluate("document.activeElement.blur()")
        target = page.locator(selector) if selector else page
        target.screenshot(path=OUTPUT / ("animation-" + label + "-after.png"), animations="disabled")


def open_page(browser, width, height, errors, touch=False, observe=False):
    page = browser.new_page(offline=True, viewport={"width": width, "height": height},
                            is_mobile=touch, has_touch=touch)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: errors.append(r.url) if r.url.startswith("http") else None)
    if observe:
        # Capture the report decoded by the packaged host itself. Saving
        # returns binary bytes, so it does not replace the visible preview.
        page.add_init_script("""{
            const parse = JSON.parse
            JSON.parse = (...args) => {
                const value = parse(...args)
                if (value?.project && value?.shots) window.wasmShots = value.shots
                return value
            }
        }""")
    page.goto(URL)
    expect(page.locator("main")).to_be_visible()
    expect(page.locator("#at")).to_have_value("41")
    return page


def width_ok(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for item in ["#tracks", "#controls", "#clips", "#edges", ".transport", ".actions"]:
        assert page.locator(item).evaluate("n => n.scrollWidth <= n.clientWidth + 1"), item


def download(page, selector="#save"):
    with page.expect_download() as result:
        page.locator(selector).click()
    return result.value.path().read_bytes()


def upload(page, data, name):
    page.locator("#upload").set_input_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})


def seek(page, at):
    page.locator("#at").fill(str(at))
    page.locator("#at").press("Enter")
    expect(page.locator("#scrub")).to_have_value(str(at))


def point_pair(page, first, second, touch):
    # Tap the actual centres. A forced click or dispatchEvent would miss
    # one button covering its neighbour. Tab order stays chronological.
    buttons = []
    for label, tick in [first, second]:
        point = page.locator(f'.point[aria-label="{label} at {tick}"]')
        point.scroll_into_view_if_needed()
        box = point.bounding_box()
        x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
        assert point.evaluate("(p,[x,y]) => document.elementFromPoint(x,y) === p", [x,y]), (label,tick)
        if touch:
            page.touchscreen.tap(x,y)
        else:
            page.mouse.click(x,y)
        expect(page.locator("#at")).to_have_value(str(tick))
        buttons.append(point)
    buttons[0].focus()
    page.keyboard.press("Enter")
    expect(page.locator("#at")).to_have_value(str(first[1]))
    page.keyboard.press("Tab")
    expect(buttons[1]).to_be_focused()
    page.keyboard.press("Space")
    expect(page.locator("#at")).to_have_value(str(second[1]))


def adjacent_keys(page):
    loc = page.locator
    # The demo cues fit side by side on desktop. Shrinking the existing
    # timeline must repack them without switching clips or reloading.
    point_pair(page, ("Attack",34), ("Hit",41), False)
    page.set_viewport_size({"width":320, "height":568})
    point_pair(page, ("Attack",34), ("Hit",41), True)
    page.set_viewport_size({"width":1440, "height":960})
    loc("#clips button").first.click()
    loc("#edit-settings").click()
    loc("#options input").last.fill("180")
    loc("#apply").click()
    for tick in [6,7]:
        seek(page,tick)
        loc("#edit-keys").click()
        loc("#options input").last.fill(str(tick))
        loc("#apply").click()
        loc("#edit-sprites").click()
        loc("#options select").select_option(str(tick-5))
        loc("#apply").click()
        loc("#edit-marks").click()
        loc("#apply").click()
    for width, height in [(1440,960), (320,568)]:
        page.set_viewport_size({"width":width, "height":height})
        for a,b in [("Arm","Arm"), ("Cell 1","Cell 2"), ("Step","Step")]:
            point_pair(page, (a,6), (b,7), width == 320)
        width_ok(page)


def translated_pose(page):
    # Pose zero leaves the pier empty. Each group of three then paints
    # one pose without a marker, with Damage and with Strike.
    def key(bone, tick, x=0, y=0, turn=0):
        return dict(bone=bone, tick=tick, delta=dict(x=x, y=y, turn=turn))

    data = json.loads(download(page, "#export"))
    data["cues"] = []
    data["graph"]["edges"] = []
    data["graph"]["states"] = [dict(
        name="Offset", time=dict(ticks=10, looping=False),
        keys=[key(0,0,-2048,-10), key(0,1,0,-10), key(0,3,0,-10), key(0,4,100,-10),
              key(2,0), key(2,6), key(2,7,25), key(3,0,turn=-90),
              key(4,0,y=-10), key(4,6,y=-10), key(4,7)],
        sprites=[dict(tick=0,cell=2)],
        marks=[dict(tick=t,event=e) for t,e in [(2,3),(3,2),(5,3),(6,2),(8,3),(9,2)]]
    )]
    upload(page, json.dumps(data).encode(), "offset.json")
    expect(page.locator("#sceneState")).to_have_text("Offset")
    positions = page.evaluate("""() => {
        const canvas=document.getElementById("stage"), g=canvas.getContext("2d")
        const scrub=document.getElementById("scrub"), w=canvas.width, h=canvas.height
        function pixels(tick) {
            scrub.value=tick
            scrub.dispatchEvent(new Event("input"))
            return new Uint32Array(g.getImageData(0,0,w,h).data.buffer)
        }
        function right(a,b,top=0,bottom=h) {
            let x=-1
            for(let i=top*w;i<bottom*w;i++) if(a[i]!==b[i])x=Math.max(x,i%w)
            if(x<0)throw Error("Missing pose, shadow or effect")
            return x
        }
        const pier=pixels(0)
        return [1,4,7].map(t=>{
            const pose=pixels(t)
            // Raised boots leave only the shadow on the deck.
            return [right(pier,pose,0,500), right(pier,pose,500),
                    right(pose,pixels(t+1)), right(pose,pixels(t+2))]
        })
    }""")
    start, hips, joints = positions
    # 100 sprite pixels × 1.46 × two canvas pixels per stage unit.
    assert all(abs(b-a-292) <= 1 for a,b in zip(start,hips)), positions
    # Shift only the helmet and wrist. The arm points right, so the
    # wrist's local Y becomes horizontal. Allow one raster pixel.
    assert joints[1] == hips[1], positions
    assert abs(joints[2]-hips[2]-73) <= 1 and abs(joints[3]-hips[3]-29) <= 1, positions
    seek(page,6)
    save(page,"translated",".scene")


def rates(page, report):
    # Compare the full pose, including rotations and both weighted
    # coordinates of each vertex, before testing the visible projection.
    observed = page.evaluate("window.wasmShots")
    assert len(observed) == len(report["shots"]) == 181
    for at, (wasm, native) in enumerate(zip(observed, report["shots"])):
        assert len(wasm["local"]) == len(wasm["joints"]) == 9 and len(wasm["scarf"]) == 10
        assert wasm == native, f"Native/Wasm shot mismatch at {at}"

    # Drive the actual transport without depending on the display refresh.
    # Read every visible decision and compare matching frames byte for byte
    # in the browser, including after a stall that skips the interruption.
    result = page.evaluate("""({project, shots}) => {
        const id = s => document.getElementById(s), canvas = id("stage")
        const names = project.graph.states.map(c=>c.name)
        const signals = ["Completion","Walk","Attack","Hit","Rest"]
        const first = shots.findIndex((s,i)=>i>0 && s.decision.age===0)
        const raf = window.requestAnimationFrame, cancel = window.cancelAnimationFrame
        let fn, count = 0
        const pixels = new Map()
        const capture = new Set([0,10,34,40,41,42,72,104,180])
        const rates = [60,30,144,1]
        try {
            window.requestAnimationFrame = callback => { fn=callback; return 1 }
            window.cancelAnimationFrame = () => { fn=undefined }
            Object.defineProperty(performance,"now",{value:()=>0, configurable:true})
            for (const hz of rates) {
                id("rewind").click()
                id("toggle").click()
                for(let frame=0; frame<=3*hz; frame++) {
                    const now=frame*1000/hz
                    if(frame)fn(now)
                    const at=Math.min(180,Math.floor(frame*60/hz))
                    const s=shots[at], d=s.decision
                    const label=["","Step","Strike","Damage"][d.event]
                    const initial=first<0 || at<first
                    const pair=initial ? names[d.state] : names[d.source]+" → "+names[d.state]
                    const reason=initial ? "Initial pose" :
                        (d.interrupted ? "Interrupted blend · " : "Triggered by ")+signals[d.reason]
                    const edge=id("edges").querySelector("[aria-current=true]")
                    if(id("statePair").textContent!==pair || id("sceneState").textContent!==names[d.state] ||
                       id("reason").textContent!==reason ||
                       (initial ? edge : edge?.title!==pair || edge.querySelector("span").textContent!==signals[d.reason]))
                        throw Error(hz+" Hz transition at "+at+" expected "+pair+" / "+reason)
                    if(+id("at").value!==at || +id("signal").value!==s.signal ||
                       id("sceneEffect").textContent!==label || id("decision").querySelector("meter").value!==d.weight ||
                       id("decision").querySelector("p").textContent!=="Local tick "+d.sample.tick+" · Cell "+s.cell ||
                       ["health","steps","strikes"].some(k=>+id(k).textContent!==s.score[k]))
                        throw Error(hz+" Hz mismatch at "+at)
                    if(capture.has(at)) {
                        const image=canvas.toDataURL()
                        if(hz===60)pixels.set(at,image)
                        if(pixels.get(at)!==image)throw Error(hz+" Hz pixels at "+at)
                    }
                    count++
                }
                if(id("toggle").getAttribute("aria-label")!=="Play")throw Error("did not pause")
            }
            return [count,pixels.size]
        } finally {
            delete performance.now
            window.requestAnimationFrame=raf
            window.cancelAnimationFrame=cancel
        }
    }""", report)
    assert result == [709, 9], result


def playback(page):
    loc = page.locator
    expect(loc("#decision")).to_contain_text("Interrupted blend · Hit")
    expect(loc("#health")).to_have_text("90")
    expect(loc("#sceneEffect")).to_have_text("Damage")
    width_ok(page)
    save(page, "hit")
    original = download(page)
    assert original.startswith(b"FWRN")
    with TemporaryDirectory() as tmp:
        run = Path(tmp) / "signal.fwrn"
        run.write_bytes(original)
        native = json.loads(subprocess.check_output(["target/poses", "report", run]))
        rates(page, native)
        for _ in range(3):
            page.get_by_role("button", name="Damage at 41", exact=True).click()
            expect(loc("#health")).to_have_text("90")
            loc("#previous").click()
            expect(loc("#health")).to_have_text("100")
            loc("#next").click()
        assert download(page) == original
        loc("#signal").select_option("0")
        loc("#cue").click()
        expect(loc("#difference")).to_have_text("First change at boundary 41")
        expect(loc("#sceneState")).to_have_text("Attack")
        expect(loc("#health")).to_have_text("100")
        loc("#next").click()
        expect(loc("#sceneEffect")).to_have_text("Strike")
        expect(loc("#strikes")).to_have_text("1")
        trial = download(page)
        run.write_bytes(trial)
        fork = json.loads(subprocess.check_output(["target/poses","report",run]))
        assert native["shots"][:41] == fork["shots"][:41]
        assert fork["shots"][180]["score"] == dict(strikes=2, steps=7, health=100)
        rates(page, fork)
        assert download(page) == trial
        loc("#original").click()
        assert download(page) == original
        expect(loc("#cue")).to_be_disabled()
        expect(loc("#new")).to_be_disabled()
        loc("#trial").click()
        assert download(page) == trial
        loc("#back").click()
        assert download(page) == original
        loc("#redo").click()
        assert download(page) == trial
        corrupt = trial[:-1] + bytes([trial[-1]^1])
        for bad in [corrupt,b"",b" "*524289]:
            upload(page, bad, "bad.fwrn")
            expect(loc("#status")).to_have_class("error")
            assert download(page) == trial
        page.once("dialog", lambda d: d.dismiss())
        upload(page,original,"one.fwrn")
        expect(loc("#trial")).to_have_attribute("aria-pressed","true")
        assert download(page) == trial
        page.once("dialog", lambda d: d.accept())
        upload(page,trial,"two.fwrn")
        expect(loc("#trial")).to_be_disabled()
        assert download(page) == trial
        upload(page,original,"one.fwrn")
        expect(loc("#health")).to_have_text("90")
        assert download(page) == original
        # A different branch from the same original needs its own take number.
        seek(page,96)
        loc("#signal").select_option("0")
        loc("#cue").click()
        expect(loc("#context")).to_have_text("Take 3")
        expect(loc("#difference")).to_have_text("First change at boundary 96")
        with page.expect_download() as saved:
            loc("#save").click()
        assert saved.value.suggested_filename == "tern-3.fwrn"
        assert json.loads(download(page,"#export"))["take"] == 3


def discard(page):
    loc = page.locator
    seek(page,96)
    before = download(page)
    loc("#new").click()
    loc("#apply").click()
    seek(page,7)
    page.once("dialog",lambda d:d.dismiss())
    loc("#reset").click()
    expect(loc("#at")).to_have_value("7")
    page.once("dialog",lambda d:d.accept())
    loc("#reset").click()
    expect(loc("#at")).to_have_value("96")
    expect(loc("#trial")).to_be_disabled()
    assert download(page) == before


def author(page):
    loc = page.locator
    options = loc("#options")
    # Edit every track and exercise an invalid shortening and a duplicate edge.
    loc("#rig").click()
    loc("#clips button").nth(2).click()
    seek(page,8)
    expect(loc("#sceneEffect")).to_have_text("Strike")
    save(page,"rig")
    loc("#edit-keys").click()
    expect(options.locator("input")).to_have_count(3)
    options.locator("input").last.fill("-90")
    loc("#apply").click()
    expect(loc("#editor")).not_to_be_visible()
    for side in ["#original","#trial"]:
        loc(side).click()
        expect(loc("#timelineTitle")).to_have_text("Attack")
        expect(loc("#at")).to_have_value("8")
    loc("#edit-sprites").click()
    options.locator("select").select_option("1")
    loc("#apply").click()
    expect(loc("#decision p")).to_contain_text("Cell 1")
    loc("#edit-marks").click()
    loc("#remove").click()
    expect(loc("#sceneEffect")).to_have_text("")
    seek(page,6)
    loc("#edit-marks").click()
    options.locator("select").select_option("1")
    loc("#apply").click()
    expect(loc("#sceneEffect")).to_have_text("Strike")
    loc("#edit-settings").click()
    options.locator("input").last.fill("2")
    loc("#apply").click()
    expect(loc("#failure")).to_contain_text("new end")
    loc("#cancel").click()
    loc("#new").click()
    options.locator("input").first.fill("Attack")
    loc("#apply").click()
    expect(loc("#failure")).to_contain_text("different")
    options.locator("input").first.fill("Bow")
    options.locator("input").last.fill("15")
    loc("#apply").click()
    expect(loc("#timelineTitle")).to_have_text("Bow")
    expect(loc("#end")).to_have_text("/ 14")
    seek(page,7)
    # The earlier project has no Bow. Its sequence cursor is independent
    # of the local tick in the trial's new clip.
    for leave, resume in [("#original","#trial"), ("#back","#redo")]:
        loc(leave).click()
        expect(loc("#timelineTitle")).to_have_text("Sequence")
        expect(loc("#at")).to_have_value("41")
        loc(resume).click()
        expect(loc("#at")).to_have_value("41")
        loc("#clips button").last.click()
        seek(page,7)
    loc("#bone").select_option("2")
    loc("#edit-keys").click()
    options.locator("input").last.fill("34")
    loc("#apply").click()
    loc("#edit-sprites").click()
    options.locator("select").select_option("3")
    loc("#apply").click()
    loc("#edit-marks").click()
    loc("#apply").click()
    expect(loc("#steps")).to_have_text("1")
    loc("#addEdge").click()
    source, reason, target = options.locator("select").all()
    source.select_option("0")
    reason.select_option("0")
    target.select_option("4")
    loc("#apply").click()
    expect(loc("#failure")).to_contain_text("loop")
    reason.select_option("1")
    loc("#apply").click()
    expect(loc("#failure")).to_contain_text("already")
    reason.select_option("4")
    options.locator("input").fill("7")
    loc("#apply").click()
    expect(loc("#editor")).not_to_be_visible()
    loc("#sequence").click()
    seek(page,1)
    loc("#signal").select_option("4")
    loc("#cue").click()
    expect(loc("#sceneState")).to_have_text("Bow")
    expect(loc("#decision")).to_contain_text("14.2%")
    seek(page,8)
    expect(loc("#steps")).to_have_text("1")
    expect(loc("#decision p")).to_contain_text("Cell 3")
    saved = download(page)
    document = download(page,"#export")
    project = json.loads(document)
    clip = project["graph"]["states"][4]
    assert [k["tick"] for k in clip["keys"]] == [0,7]
    assert clip["keys"][1]["delta"]["turn"] == 34
    assert clip["marks"] == [dict(tick=7,event=1)]
    loc("#edges button").last.click()
    loc("#remove").click()
    expect(loc("#sceneState")).to_have_text("Idle")
    page.once("dialog",lambda d:d.accept())
    loc("#reset").click()
    expect(loc("#trial")).to_be_disabled()
    expect(loc("#health")).to_have_text("90")
    upload(page,document,"bow.json")
    expect(loc("#clips button")).to_have_count(5)
    assert download(page) == saved
    loc("#edges button").last.click()
    options.locator("input").fill("0")
    loc("#apply").click()
    seek(page,1)
    expect(loc("#decision")).to_contain_text("100%")
    loc("#original").click()
    assert download(page) == saved


def responsive(page, width):
    loc=page.locator
    width_ok(page)
    if width==390:
        save(page,"phone")
    point_pair(page, ("Attack",34), ("Hit",41), True)
    loc("#rig").tap()
    loc("#previous").tap()
    expect(loc("#health")).to_have_text("100")
    loc("#next").tap()
    expect(loc("#health")).to_have_text("90")
    loc("#clips button").nth(1).tap()
    loc("#edit-keys").tap()
    expect(loc("#editor")).to_be_visible()
    loc("#options input").last.fill("12")
    loc("#apply").tap()
    expect(loc("#trial")).to_have_attribute("aria-pressed","true")
    width_ok(page)
    loc("#sequence").tap()
    expect(loc("#timelineTitle")).to_have_text("Sequence")
    loc("#signal").select_option("0")
    loc("#cue").tap()
    expect(loc("#health")).to_have_text("100")
    loc("#back").tap()
    expect(loc("#health")).to_have_text("90")
    width_ok(page)


if __name__ == "__main__":
    with sync_playwright() as p:
        browser=p.chromium.launch(channel="chrome",headless=True,chromium_sandbox=True)
        failures=[]
        page=open_page(browser,1440,960,failures,observe=True)
        playback(page)
        page.close()
        page=open_page(browser,1440,960,failures)
        discard(page)
        page.close()
        page=open_page(browser,1440,960,failures)
        author(page)
        page.close()
        page=open_page(browser,1440,960,failures,True)
        adjacent_keys(page)
        page.close()
        page=open_page(browser,1440,960,failures)
        translated_pose(page)
        page.close()
        print("Offline Chrome",browser.version,"animation, branching, 30/60/144 Hz and stalls passed",flush=True)
        for w,h in [(390,844),(320,568),(568,320),(768,1024),(1024,768)]:
            page=open_page(browser,w,h,failures,True)
            responsive(page,w)
            page.close()
            print("Touch",w,h,"passed",flush=True)
        browser.close()
        assert not failures, failures
