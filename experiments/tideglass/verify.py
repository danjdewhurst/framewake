"""Compare the full bottom-up frame, recorded observations and device work offline."""
import base64
from collections import namedtuple
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

ROOT = Path(sys.argv[1]).resolve()
URL = (ROOT / "tideglass.html").as_uri()
ENV = dict(os.environ, SDL_VIDEODRIVER="offscreen", LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS="2")
WARM = [44, 192, 270]
PATH = [0, 16, 32, 44, 48, 96, 144, 176, 184, 192, 200, 208, 218, 265, 270, 304, 351, 192, 0]
REFERENCES = {0: "coast", 192: "doorway", 218: "hall"}
N = 800 * 450 * 4
Frame = namedtuple("Frame", "facts ms rgba")
READ = """([tick, flags, yaw]) => {
    const c = document.querySelector("canvas"), gl = c.getContext("webgl2")
    const px = new Uint8Array(800*450*4)
    if (typeof tick === "number") {
        document.getElementById("fog").checked = !!(flags & 1)
        document.getElementById("local").checked = !!(flags & 2)
        document.getElementById("yaw").value = yaw
        document.getElementById("tick").value = tick
    }
    const start = performance.now()
    if (tick === "capture") document.getElementById("capture").click()
    else if (tick !== null) document.getElementById("tick").dispatchEvent(new Event("input"))
    gl.readPixels(0,0,800,450,gl.RGBA,gl.UNSIGNED_BYTE,px)
    const ms = performance.now()-start
    if (!c.dataset.frame || gl.getError()) throw Error(document.getElementById("notice").textContent)
    return [c.dataset.frame, ms, px.toBase64()]
}"""


def native(tier, mask, flags, yaw, steps, *, pixels=True):
    args = [str(ROOT / "route"), *map(str, [tier, mask, flags, yaw, *steps])]
    output = subprocess.PIPE if pixels else subprocess.DEVNULL
    run = subprocess.run(args, env=ENV, stdout=output, stderr=subprocess.PIPE, timeout=90)
    assert run.returncode == 0, run.stderr.decode()
    frames, captures = [], []
    for row in run.stderr.decode().splitlines():
        if row.startswith("frame "):
            k = len(frames)*N
            fields = row.split()
            rgba = run.stdout[k:k+N] if pixels else None
            frames.append(Frame(list(map(int, fields[1:-1])), float(fields[-1]), rgba))
        if row.startswith("capture "):
            _, size, cost = row.split()
            captures.append((int(size), float(cost)))
    assert len(frames) == sum(isinstance(t, int) for t in steps)
    assert len(captures) == steps.count("capture")
    assert not pixels or len(frames)*N == len(run.stdout)
    return frames, captures


def web(page, tick=None, flags=3, yaw=0):
    facts, ms, data = page.evaluate(READ, [tick, flags, yaw])
    return Frame(list(map(int, facts.split())), ms, base64.b64decode(data, validate=True))


def reference(page, name):
    path = Path(__file__).with_name("views") / (name + "-after.png")
    raw = page.evaluate("""async data => {
        const image = new Image()
        image.src = "data:image/png;base64," + data
        await image.decode()
        if (image.width!==800 || image.height!==450) throw Error("Wrong reference dimensions")
        const ctx = new OffscreenCanvas(800,450).getContext("2d")
        ctx.setTransform(1,0,0,-1,0,450)
        ctx.drawImage(image,0,0)
        return new Uint8Array(ctx.getImageData(0,0,800,450).data.buffer).toBase64()
    }""", base64.b64encode(path.read_bytes()).decode("ascii"))
    return base64.b64decode(raw, validate=True)


def compare(a, b, label):
    assert len(a) == len(b) == N
    assert a[3::4] == b[3::4] == b"\xff"*(N//4)
    if a == b:
        return 0.0, 0.0
    differences = [abs(x-y) for x, y in zip(a, b)]
    mean = sum(differences) / (800*450*3)
    large = sum(d > 24 for d in differences) / (800*450*3)
    assert mean < 1 and large < 0.005, (label, mean, large)
    return mean, large


def smooth(t):
    t = min(1, max(0, t))
    return t*t*(3-2*t)


def inspect(pair, tick, tier, mask, flags, gameplay):
    a, b = pair
    assert a.facts == b.facts, (a.facts, b.facts)
    f = a.facts
    assert f[:2] == [tick, tier]
    assert gameplay.setdefault(tick, f[2:8]) == f[2:8]
    assert f[5] == min(tick, 240)*300
    if tick == 351:
        assert f[2:8] == [139800, 84000, -180000, 72000, 8, 1]
    z = 12-tick/16
    weights = [smooth((11-z)/2)*smooth((z+1)/2), smooth((1-z)/2)]
    active = [tier > 1 and bool(mask & bit) for bit in [2, 4]]
    expected = [round(w*1000) if live and flags & 2 else 0 for w, live in zip(weights, active)]
    assert f[8:10] == expected, (tick, f, expected)
    textures = 128**2*4 + 4 + 24*(192**2 if mask & 1 else 1)
    if tier > 1:
        textures += 7*(800*450 + (400*225 if tier == 2 else 800*450+200*112))
        textures += sum(active)*6*7*(80 if tier == 2 else 128)**2
    assert f[11] == textures and f[10] > 0
    assert f[12] == f[10]*40*(1 if tier == 1 else 2) + 120*(tier-1)
    return compare(a.rgba, b.rgba, f)


def select(page, tier, mask):
    for name, value in [("quality", tier), ("source", mask)]:
        control = page.locator("#" + name)
        if control.input_value() != str(value):
            control.select_option(str(value))
            assert control.input_value() == str(value), page.inner_text("#notice")


def paired(page, gameplay, ticks, *, tier=3, mask=7, flags=3, yaw=0):
    select(page, tier, mask)
    frames, _ = native(tier, mask, flags, yaw, ticks)
    result = {}
    for t, a in zip(ticks, frames, strict=True):
        pair = a, web(page, t, flags, yaw)
        inspect(pair, t, tier, mask, flags, gameplay)
        result[t] = tuple(f.rgba for f in pair)
    return result


def timing(values):
    return "%.2f / %.2f" % (median(values), max(values))


def route(page, gameplay):
    originals, refs = {}, {t: reference(page, name) for t, name in REFERENCES.items()}
    for tier, mask in [(3, 1), (1, 7), (2, 7), (3, 7)]:
        select(page, tier, mask)
        count = 10 if tier > 1 and mask == 7 else 0
        frames, captures = native(tier, mask, 3, 0, WARM + ["capture"]*count + PATH)
        errors, costs, seen, refresh = [], [[], []], {}, []
        for i, (t, a) in enumerate(zip(WARM+PATH, frames, strict=True)):
            if i == len(WARM):
                for size, _ in captures:
                    data = page.evaluate("""() => {
                        const button = document.querySelector("#capture")
                        delete button.dataset.measure
                        button.click()
                        return button.dataset.measure
                    }""")
                    size_web, ms = data.split()
                    assert int(size_web) == size == captures[0][0] and 0 < size <= 36000*40
                    assert size % (3*40) == 0
                    refresh.append(float(ms))
            b = web(page, t)
            errors.append(inspect((a, b), t, tier, mask, 3, gameplay))
            pair = a.rgba, b.rgba
            assert seen.setdefault(t, pair) == pair, ("unstable frame", t)
            if i >= len(WARM):
                costs[0].append(a.ms)
                costs[1].append(b.ms)
            if tier == 3 and mask == 7 and t in refs:
                for pixels in pair:
                    compare(pixels, refs[t], ("reference", t))
        assert all(len({pair[host] for pair in seen.values()}) == len(seen) for host in (0, 1))
        for t in [0, 44, 192, 218, 351]:
            originals[tier, mask, t] = seen[t]
        print("tier", tier, "mask", mask, "texture and frame bytes", *a.facts[-2:],
              "worst mean / fraction above 24", *(round(max(v), 6) for v in zip(*errors)),
              "Linux and Chrome ms median / max", *map(timing, costs), flush=True)
        if count:
            print("capture bytes", captures[0][0], "Linux and Chrome ms median / max",
                  timing([cost for _, cost in captures[1:]]), timing(refresh[1:]), flush=True)
    return originals


def reuse(page, originals):
    # Alternate the order within each pair. Both paths redraw and read
    # the same doorway. The baseline also refreshes every probe face.
    select(page, 3, 7)
    expected = originals[3, 7, 192]
    order = [False, True, True, False]*5
    steps = [192]
    for fresh in order:
        if fresh:
            steps.append("capture")
        steps.append(192)
    frames, captures = native(3, 7, 3, 0, steps)
    assert (frames[0].rgba, web(page, 192).rgba) == expected
    costs = [[[], []], [[], []]]
    uploads = iter(captures)
    for i, (fresh, a) in enumerate(zip(order, frames[1:], strict=True)):
        b = web(page, "capture" if fresh else 192)
        assert a.facts == b.facts == frames[0].facts and (a.rgba, b.rgba) == expected
        ms = a.ms + (next(uploads)[1] if fresh else 0)
        if i >= 2:
            costs[fresh][0].append(ms)
            costs[fresh][1].append(b.ms)
    for label, measurements in zip(["Retained", "Recaptured"], costs):
        print(label, "doorway Linux and Chrome ms median / max", *map(timing, measurements), flush=True)


def storage(page, originals):
    # Observe the actual WebGL requests after timing. Count requested
    # payloads rather than guessing driver padding, residency or copies.
    page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        window.calls = []
        const deleted = new Set()
        window.tracked = ["texImage2D","bufferData","deleteTexture","deleteBuffer",
                          "createProgram","createVertexArray","createBuffer","deleteProgram","deleteVertexArray"]
        for (const name of tracked) {
            const call = gl[name].bind(gl)
            gl[name] = (...args) => {
                if (name === "texImage2D")
                    calls.push(["image",args[3]*args[4]*(args[2] === gl.DEPTH_COMPONENT24 ? 3 : 4)])
                else if (name === "bufferData") calls.push(["buffer",args[1].byteLength ?? args[1]])
                else {
                    if (name.startsWith("delete")) {
                        if (!args[0] || deleted.has(args[0])) throw Error("Invalid "+name)
                        deleted.add(args[0])
                    }
                    calls.push([name,1])
                }
                return call(...args)
            }
        }
    }""")
    old_images, old_programs = 33, 5
    for tier, passes, programs in [(1, 1, 1), (2, 15, 4), (3, 16, 5)]:
        select(page, tier, 7)
        f = web(page)
        assert f.rgba == originals[tier, 7, 192][1]
        calls = page.evaluate("calls.splice(0)")
        names = [k for k, _ in calls]
        assert names.count("deleteTexture") == old_images
        for kind in ["Program", "VertexArray", "Buffer"]:
            assert names.count("create"+kind) == programs
            assert names.count("delete"+kind) == old_programs
        old_images, old_programs = 3+2*(passes-1), programs
        images = [n for k, n in calls if k == "image"]
        buffers = [n for k, n in calls if k == "buffer"]
        assert len(images) == old_images and sum(images) == f.facts[11]
        assert len(buffers) == (1 if tier == 1 else tier+2)
        if tier > 1:
            assert 0 < buffers[0] < f.facts[10]*40
        presentation = buffers[1:] if tier > 1 else buffers
        assert sum(presentation) == f.facts[12]
        web(page, 192)
        assert page.evaluate("calls.splice(0)") == [["buffer", n] for n in presentation]
        print("tier", tier, "WebGL image and buffer payloads", sum(images), sum(buffers), flush=True)
    page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        for (const name of tracked) delete gl[name]
        delete window.tracked
        delete window.calls
    }""")


def rgb(image, x, y):
    k = (800*y+x)*4
    return image[k:k+3]


def linear(c):
    t = c/255
    return t/12.92 if t <= 0.04045 else ((t+0.055)/1.055)**2.4


def srgb(t):
    return round(255*(12.92*t if t <= 0.0031308 else 1.055*t**(1/2.4)-0.055))


def device_checks(browser):
    # Run the same test-only exports against two real devices. Switch
    # contexts between lost() and restore(), outside the player.
    work = ROOT.parent
    linux = subprocess.run([work/"device"], env=ENV, capture_output=True, timeout=30)
    assert linux.returncode == 0, linux.stderr.decode()
    page = browser.new_page(offline=True)
    driver = Path(__file__).resolve().parents[2]/"effects3d"/"gl.mjs"
    chrome = page.evaluate("""async ([module,binary]) => {
        const {webGL} = await import("data:text/javascript;base64,"+module)
        let api, device, gl, interrupt = false
        const samples = []
        function reset() {
            if (device) {
                device.lost()
                gl.getExtension("WEBGL_lose_context").loseContext()
            }
            gl = new OffscreenCanvas(32,32).getContext("webgl2",{alpha:false,antialias:false})
            device = webGL(gl,() => api.memory)
        }
        reset()
        const env = {}
        for (const name of Object.keys(device.env)) env[name] = (...args) => device.env[name](...args)
        env.tide_reset = reset
        env.tide_interrupt = () => { interrupt = true }
        env.fwfx_redraw = n => {
            if (!interrupt) return device.env.fwfx_redraw(n)
            interrupt = false
            gl.drawArrays(gl.TRIANGLES,0,-1)
        }
        env.tide_sample = () => {
            const pixel = new Uint8Array(4)
            gl.readPixels(16,16,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
            samples.push(...pixel)
        }
        const {instance} = await WebAssembly.instantiate(Uint8Array.fromBase64(binary),{env})
        api = instance.exports
        api.__wasm_call_ctors()
        const log = api.blood_alloc(4096,16) >>> 0
        if (!log || !api.tide_check(log,4096) || interrupt || gl.getError()) {
            const message = new Uint8Array(api.memory.buffer,log,4096)
            throw Error(new TextDecoder().decode(message.subarray(0,message.indexOf(0))) || "Device check failed")
        }
        return samples
    }""", [base64.b64encode(p.read_bytes()).decode("ascii") for p in (driver, work/"device.wasm")])
    page.close()

    # The white mirror uses 5% roughness, Reinhard and no lights. Account
    # for both RGBA8 round trips, including the reserved clear code.
    expected = [255]*8  # White chart after a full draw and after restoration.
    for gain in [0, 2]:
        ambient = linear(128)*gain
        for mode in ["diffuse", "emission", "sky", "hemisphere", "blend"]:
            for albedo in [0.5, 0.25, 0.125]:
                if mode in ("diffuse", "emission", "blend"):
                    light = albedo*(ambient + (0 if mode == "diffuse" else 3.8))
                    code = round(1 + 254*light/(1+light))
                    reflected = (code-1)/(255-code)
                    if mode == "blend":
                        reflected = 0.5*(reflected + 1.5*gain)
                else:
                    reflected = 1.5*gain if mode == "sky" else ambient
                radiance = 0.95*reflected + 0.05*ambient
                expected.append(srgb(round(255*radiance/(1+radiance))/255))
            expected.append(255)
    for host, actual in [("Linux", linux.stdout), ("Chrome", chrome)]:
        assert len(actual) == len(expected)
        error = max(abs(a-b) for a, b in zip(actual, expected))
        assert error <= 1, (host, list(actual), expected)
        print(host, "retained views and 0% / 200% ambient patches passed. Worst channel error", error, flush=True)


def fog_and_sky(page, gameplay, originals):
    # Direct avoids postprocessing. Unproject pixels on the open sea at
    # y=-0.8 and on the polished floor at y=0 from the known camera heights.
    clear = paired(page, gameplay, [0, 192], tier=1, flags=0)
    worst = 0
    for t, scale, pitch, height, columns in [(0, 1.70, -0.022, 2.73, [4, 30]),
                                            (192, 1.91, 0.046, 1.93, [365, 460])]:
        for a, b in zip(clear[t], originals[1, 7, t]):
            for x in columns:
                for y in range(65, 186, 8):
                    u, v = (x-399.5)/(225*scale), (y-224.5)/(225*scale)
                    distance = height*math.sqrt(1+u*u+v*v)/(math.sin(pitch)-v*math.cos(pitch))
                    f = smooth((distance-7)/60)
                    for start, colour, actual in zip(rgb(a, x, y), [255, 148, 109], rgb(b, x, y)):
                        # Invert exponential tone mapping, mix the linear
                        # radiance and re-encode. Allow RGBA8 rounding.
                        expected = srgb(1-(1-linear(start))**(1-f)*math.exp(-1.16*linear(colour)*f))
                        worst = max(worst, abs(actual-expected))
                        assert abs(actual-expected) <= 2, ("fog", t, x, y, expected, actual)
                    if distance <= 7:
                        assert rgb(a, x, y) == rgb(b, x, y)
    # Project the authored disk independently. Positive rotation carries
    # +X toward -Z. The matte pier should not follow the sky.
    for yaw in (0, 15, -15):
        turned = paired(page, gameplay, [0], tier=1, yaw=yaw)[0]
        angle = math.atan2(-0.32, 1)-math.radians(yaw)-0.048
        h = 0.204/math.hypot(1, 0.32)
        w = math.cos(angle)*math.cos(-0.022)-h*math.sin(-0.022)
        x = int(400+225*1.70*math.sin(angle)/w)
        y = int(225+225*1.70*(math.cos(angle)*math.sin(-0.022)+h*math.cos(-0.022))/w)
        for a, b in zip(originals[1, 7, 0], turned):
            assert min(rgb(b, x, y)) > 210, ("sun", yaw, x, y, rgb(b, x, y))
            if yaw:
                assert min(rgb(a, x, y)) < 190
            assert patch(a, 550, 20, 180, 60) == patch(b, 550, 20, 180, 60)
    print("Independent sun positions and radial fog passed. Worst channel error", worst, flush=True)


def patch(image, x, y, w, h):
    return b"".join(image[(800*j+x)*4:(800*j+x+w)*4] for j in range(y, y+h))


def reflections(page, gameplay, originals):
    ticks = [0, 44, 192, 218]
    disabled = paired(page, gameplay, ticks, flags=1)
    pier = paired(page, gameplay, ticks, mask=3)
    hall = paired(page, gameplay, ticks, mask=5)
    for t in ticks:
        both = originals[3, 7, t]
        sky = originals[3, 1, t]
        assert disabled[t] == sky
        if t == 0:
            assert both == pier[t] == hall[t] == sky
        elif t == 44:
            assert both == pier[t] and hall[t] == sky
        elif t == 218:
            assert both == hall[t] and pier[t] == sky
        else:
            for host in [0, 1]:
                assert len({pair[host] for pair in [sky, both, pier[t], hall[t]]}) == 4
        for a, b in zip(both, sky):
            assert patch(a, 0, 330, 800, 120) == patch(b, 0, 330, 800, 120)
            if t == 44:
                assert patch(a, 540, 22, 180, 60) == patch(b, 540, 22, 180, 60)
            if t in (44, 218):
                box = (350, 90, 95, 47) if t == 44 else (620, 145, 72, 76)
                changed = sum(abs(x-y) > 12 for x, y in zip(patch(a, *box), patch(b, *box)))
                assert changed > 3000, ("reflection", t, changed)
    missing = paired(page, gameplay, [0, 218], mask=6)
    ambient = paired(page, gameplay, [0, 218], mask=0)
    assert missing[0] == ambient[0] and missing[218] != ambient[218]
    assert missing[0] != originals[3, 7, 0]
    print("Local, overlapping, missing and disabled reflections passed on both devices.", flush=True)


def recovery(page, gameplay, originals):
    select(page, 3, 7)
    before = web(page, 192)
    assert before.rgba == originals[3, 7, 192][1]
    steps = [192, "q1", 192, "q2", 192, "q3", 192, "capture", 192, "restore", 192, 270, 351]
    frames, _ = native(3, 7, 3, 0, steps)
    for f in frames:
        t, tier = f.facts[:2]
        assert gameplay[t] == f.facts[2:8]
        if t != 270:
            assert f.rgba == originals[tier, 7, t][0]
    for q in [1, 2, 3]:
        page.select_option("#quality", str(q))
        current = web(page)
        assert current.facts[2:8] == before.facts[2:8]
        assert current.rgba == originals[q, 7, 192][1]
    # Reject an allocation and a failure after a candidate has started
    # writing its faces. Neither may overwrite the installed renderer.
    page.evaluate("""() => {
        window.gl = document.querySelector("canvas").getContext("webgl2")
        gl.createTexture = () => { delete gl.createTexture; return null }
    }""")
    page.select_option("#quality", "2")
    expect(page.locator("#notice")).to_contain_text("Kept the previous lighting")
    assert page.input_value("#quality") == "3" and web(page).rgba == before.rgba
    # Reject a source edit only after the candidate writes its final
    # screen image. The player must redraw the previous graph.
    page.evaluate("""() => {
        const draw = gl.drawArrays.bind(gl)
        gl.drawArrays = (...args) => {
            draw(...args)
            if (!gl.getParameter(gl.FRAMEBUFFER_BINDING)) {
                delete gl.drawArrays
                draw(gl.TRIANGLES,0,-1)
            }
        }
    }""")
    page.select_option("#source", "1")
    expect(page.locator("#notice")).to_contain_text("Display draw failed")
    assert page.input_value("#source") == "7" and web(page).rgba == before.rgba
    page.evaluate("""() => {
        window.failCapture = () => {
            const draw = gl.drawArrays.bind(gl)
            let left = 7
            gl.drawArrays = (...args) => {
                draw(...args)
                if (--left === 0) {
                    delete gl.drawArrays
                    gl.getError = () => { delete gl.getError; return gl.INVALID_OPERATION }
                }
            }
        }
        failCapture()
    }""")
    page.select_option("#quality", "2")
    expect(page.locator("#notice")).to_contain_text("Probe face draw failed")
    assert page.input_value("#quality") == "3" and web(page).rgba == before.rgba
    page.click("#capture")
    assert web(page).rgba == before.rgba
    # A failed in-place refresh may have overwritten part of a probe.
    # Block presentation until Retry has produced a complete new set.
    page.evaluate("failCapture()")
    page.click("#capture")
    expect(page.locator("#notice")).to_contain_text("Probe face draw failed")
    assert not page.get_attribute("canvas", "data-frame") and page.evaluate("document.querySelector('#controls').inert")
    page.click("#retry")
    assert web(page).rgba == before.rgba
    # Use a non-default sky and fog to exercise recovery of user state.
    selected = web(page, 270, flags=2, yaw=35)
    page.evaluate("""() => {
        window.loss = gl.getExtension("WEBGL_lose_context")
        const read = gl.getParameter.bind(gl)
        gl.getParameter = p => p === gl.DEPTH_BITS ? 16 : read(p)
        loss.loseContext()
    }""")
    expect(page.locator("#notice")).to_contain_text("Graphics paused")
    assert page.evaluate("document.querySelector('#controls').inert")
    page.evaluate("loss.restoreContext()")
    expect(page.locator("#notice")).to_contain_text("24-bit depth")
    page.evaluate("delete gl.getParameter")
    page.click("#retry")
    recovered = web(page)
    assert selected.facts == recovered.facts and selected.rgba == recovered.rgba
    assert page.input_value("#yaw") == "35" and not page.is_checked("#fog")
    assert web(page, 351).rgba == originals[3, 7, 351][1]
    print("Quality changes, recapture, context replacement, failed edits and retry passed.", flush=True)


def full_recording(page, gameplay):
    # Replay every boundary on the recovered browser and across a native
    # context replacement. Discard the images for this state comparison.
    ticks = list(range(352))
    baseline, _ = native(1, 7, 3, 0, ticks, pixels=False)
    switches = {0: 1, 176: 2, 192: 3, 208: 1}
    steps = []
    for t in ticks:
        if t in switches:
            steps.append("q" + str(switches[t]))
        steps.append(t)
        if t == 192:
            steps.append("restore")
    actual, _ = native(3, 7, 3, 0, steps, pixels=False)
    for t, original, frame in zip(ticks, baseline, actual, strict=True):
        if t in switches:
            select(page, switches[t], 7)
        values = page.evaluate("""t => {
            const slider = document.querySelector("#tick")
            slider.value = t
            slider.dispatchEvent(new Event("input"))
            return document.querySelector("canvas").dataset.frame
        }""", t)
        assert values and list(map(int, values.split())) == frame.facts, ("devices", t)
        assert original.facts[0] == frame.facts[0] == t
        assert original.facts[2:8] == frame.facts[2:8] == gameplay.setdefault(t, frame.facts[2:8]), ("replay", t)
    print("Actor origin, lift height, docking count and status matched at all 352 boundaries.", flush=True)


def bloom_failure(page, originals):
    # Fail High's bright pass. For the two retries, cap textures at the
    # installed High graph's footprint. A second graph will not fit.
    page.add_init_script("""{
        if (location.search === "?bloom") {
            const proto = WebGL2RenderingContext.prototype, draw = proto.drawArrays
            window.failBloom = true
            window.failures = 0
            window.failFace = 0
            window.limit = Infinity
            window.denied = 0
            window.live = new Set()
            const create = proto.createTexture, remove = proto.deleteTexture
            proto.createTexture = function() {
                if (live.size >= limit) { denied++; return null }
                const texture = create.call(this)
                if (texture) live.add(texture)
                return texture
            }
            proto.deleteTexture = function(texture) {
                live.delete(texture)
                return remove.call(this,texture)
            }
            proto.drawArrays = function(...args) {
                const [,,w,h] = this.getParameter(this.VIEWPORT)
                if (failFace && w === 128 && h === 128 && !--window.failFace)
                    return draw.call(this,this.TRIANGLES,0,-1)
                if (failBloom && w === 200 && h === 112) {
                    failures++
                    return draw.call(this,this.TRIANGLES,0,-1)
                }
                return draw.apply(this,args)
            }
        }
    }""")

    def standard(count, expected, kept=False):
        expect(page.locator("#notice")).to_contain_text("Kept the previous lighting" if kept else "Using Standard")
        expect(page.locator("#notice")).to_contain_text("Bright regions draw failed")
        assert page.evaluate("failures") == count
        assert not page.evaluate("document.querySelector('#controls').inert") and page.is_hidden("#retry")
        assert page.input_value("#quality") == "2" and web(page).rgba == expected

    page.goto(URL+"?bloom")
    standard(1, originals[2, 7, 44][1])
    selected = web(page, 192, flags=2, yaw=35)
    page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        const display = gl.getParameter(gl.CURRENT_PROGRAM)
        window.standardIsLive = () => gl.isProgram(display)
    }""")
    page.select_option("#quality", "3")
    standard(2, selected.rgba, kept=True)
    assert page.evaluate("standardIsLive()") and web(page).facts == selected.facts
    # A working High renderer can start failing after installation.
    # Retry must include its first screen frame in the fallback decision.
    page.evaluate("failBloom = false")
    select(page, 3, 7)
    assert not page.evaluate("standardIsLive()")
    before = web(page)
    assert page.evaluate("limit = live.size") > 0
    page.evaluate("failFace = 7")
    page.click("#capture")
    expect(page.locator("#notice")).to_contain_text("Probe face draw failed")
    page.click("#retry")
    assert page.is_hidden("#retry") and web(page).rgba == before.rgba
    assert page.evaluate("live.size === limit && !denied")
    page.click("#prev")
    assert page.input_value("#tick") == "191"
    page.evaluate("failBloom = true")
    page.click('[data-tick="192"]')
    expect(page.locator("#notice")).to_contain_text("Bright regions draw failed")
    assert page.evaluate("failures") == 3 and page.is_visible("#retry")
    page.click("#retry")
    standard(4, selected.rgba)
    assert page.evaluate("live.size < limit && !denied")
    page.evaluate("limit = Infinity")
    assert web(page).facts == selected.facts
    page.evaluate("failBloom = false")
    select(page, 3, 7)
    page.evaluate("""() => {
        failBloom = true
        window.loss = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        loss.loseContext()
    }""")
    expect(page.locator("#notice")).to_contain_text("Graphics paused")
    page.evaluate("loss.restoreContext()")
    standard(5, selected.rgba)
    assert web(page).facts == selected.facts
    assert page.input_value("#yaw") == "35" and not page.is_checked("#fog")
    page.click("#next")
    assert page.input_value("#tick") == "193"
    print("Persistent High bloom failure preserved Standard or fell back at startup, retry and restore.", flush=True)


def startup(page, originals):
    # Leave the attachment without storage above a simulated face limit.
    # Let the real driver report the incomplete framebuffer.
    page.add_init_script("""{
        const proto = WebGL2RenderingContext.prototype, image = proto.texImage2D
        window.limit = Number(new URL(location).searchParams.get("faces"))
        proto.texImage2D = function(...args) {
            if (args[8] === null && args[3] === args[4] && args[3] > limit) return
            image.apply(this,args)
        }
    }""")
    for cap, tier, label in [(80, 2, "Standard"), (0, 1, "Direct")]:
        page.goto(URL+"?faces="+str(cap))
        page.wait_for_selector("canvas[data-frame]")
        expect(page.locator("#notice")).to_contain_text("Using "+label)
        assert page.input_value("#quality") == str(tier)
        assert web(page).rgba == originals[tier, 7, 44][1]
        assert page.is_disabled("#capture") == (tier == 1)
        page.evaluate("window.limit = 128")
        select(page, 3, 7)
        assert web(page).rgba == originals[3, 7, 44][1]
    print("Startup selected Standard or Direct when probe attachments were unavailable.", flush=True)


def interactions(page):
    page.screenshot(path=ROOT/"desktop-after.png", full_page=True)
    page.focus("#tick")
    page.keyboard.press("Home")
    assert page.is_disabled("#prev")
    page.keyboard.press("End")
    assert page.is_disabled("#next") and page.inner_text("#state") == "Docked"
    page.tap("#prev")
    assert page.input_value("#tick") == "350"
    page.tap("#next")
    page.click("#play")
    expect(page.locator("#tick")).not_to_have_value("351")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    assert page.get_attribute("#play", "aria-label") == "Play"
    page.tap('[data-tick="218"]')
    page.click("canvas")
    page.keyboard.press("ArrowRight")
    assert page.input_value("#tick") == "219"
    page.keyboard.press("ArrowLeft")
    assert page.input_value("#tick") == "218"
    page.tap("#fog")
    assert not page.is_checked("#fog")
    page.tap("#fog")
    page.tap("#local")
    assert page.locator("#hall").evaluate("m => m.value") == 0
    page.tap("#local")
    for width, height in [(945, 680), (820, 520), (568, 320), (320, 480), (390, 700)]:
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
            [...document.querySelectorAll("input,select,button:not([hidden])")].every(e => {
                const r = e.getBoundingClientRect()
                return r.x>=0 && r.right<=innerWidth
            })"""), (width, height)
        page.tap("summary")
        assert page.is_visible("pre") and page.evaluate("scrollY > 0 && document.documentElement.scrollWidth <= innerWidth")
        page.tap("summary")
    page.evaluate("scrollTo(0,0)")
    page.screenshot(path=ROOT/"phone-after.png", full_page=True)
    page.set_viewport_size({"width": 1330, "height": 865})


def main():
    if not __debug__:
        raise RuntimeError("Do not disable assertions when running verification")
    issues, gameplay = [], {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        device_checks(browser)
        page = browser.new_page(offline=True, has_touch=True, viewport={"width": 1330, "height": 865})
        page.set_default_timeout(15000)
        page.on("pageerror", lambda e: issues.append(str(e)))
        page.on("request", lambda r: issues.append(r.url[:60]) if r.url.startswith(("http:", "https:")) else None)
        page.goto(URL)
        page.wait_for_selector("canvas[data-frame]")
        assert page.text_content("pre") == (ROOT/"NOTICES.txt").read_text()
        print("Chrome", browser.version, page.evaluate("""() => {
            const gl=document.querySelector("canvas").getContext("webgl2")
            const ext=gl.getExtension("WEBGL_debug_renderer_info")
            return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : "WebGL 2"
        }"""), flush=True)
        interactions(page)
        originals = route(page, gameplay)
        reuse(page, originals)
        storage(page, originals)
        fog_and_sky(page, gameplay, originals)
        reflections(page, gameplay, originals)
        recovery(page, gameplay, originals)
        full_recording(page, gameplay)
        bloom_failure(page, originals)
        startup(page, originals)
        browser.close()
    assert not issues, issues


if __name__ == "__main__":
    main()
