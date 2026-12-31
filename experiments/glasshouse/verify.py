"""Compare every camera stop on both devices and force a WebGL context restore."""

from base64 import b64decode
import hashlib
import os
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import sync_playwright

BYTES = 800 * 450 * 4


def check(value, label):
    if not value:
        raise ValueError(label)


def capture(page):
    result = page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        const px = new Uint8Array(800*450*4)
        gl.readPixels(0,0,800,450,gl.RGBA,gl.UNSIGNED_BYTE,px)
        if (gl.getError()) throw Error("Cannot read pixels")
        return px.toBase64()
    }""")
    return b64decode(result, validate=True)


def check_sampling(page):
    # Exercise the exact shader helpers in isolation. Use a 2 × 2 texture
    # with point filtering and clamp to catch an accidental sampler fallback.
    source = Path(__file__).with_name("view.blood").read_text()
    helpers = source[source.index("vec3 light("):source.index("vec3 display(")]
    samples = page.evaluate("""helpers => {
        const canvas = document.createElement("canvas")
        const gl = canvas.getContext("webgl2", {antialias: false})
        const program = gl.createProgram()
        function shader(type, text) {
            const obj = gl.createShader(type)
            gl.shaderSource(obj, "#version 300 es\\nprecision highp float;\\n" + text)
            gl.compileShader(obj)
            if (!gl.getShaderParameter(obj, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(obj))
            gl.attachShader(program, obj)
        }
        shader(gl.VERTEX_SHADER, `void main() {
            gl_Position = vec4(vec2(gl_VertexID==1 ? 3.0 : -1.0,gl_VertexID==2 ? 3.0 : -1.0),0.0,1.0);
        }`)
        shader(gl.FRAGMENT_SHADER, helpers + `
            uniform sampler2D atlas;
            out vec4 pixel;
            void main() {
                float x = gl_FragCoord.x;
                vec2 at = x<1. ? vec2(.25) : x<2. ? vec2(0.,.25) : x<3. ? vec2(-.25,.25) : vec2(1.);
                pixel = vec4(repeated(atlas,at,x>=4.),1.);
            }`)
        gl.linkProgram(program)
        if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program))
        gl.useProgram(program)
        gl.bindTexture(gl.TEXTURE_2D,gl.createTexture())
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST)
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST)
        for (const key of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])
            gl.texParameteri(gl.TEXTURE_2D,key,gl.CLAMP_TO_EDGE)
        const pixels = new Uint8Array([128,0,0,255, 0,128,0,255, 0,0,128,255, 0,0,0,255])
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,2,2,0,gl.RGBA,gl.UNSIGNED_BYTE,pixels)
        gl.viewport(0,0,5,1)
        gl.drawArrays(gl.TRIANGLES,0,3)
        const result = new Uint8Array(20)
        gl.readPixels(0,0,5,1,gl.RGBA,gl.UNSIGNED_BYTE,result)
        if (gl.getError()) throw Error("sampling readback")
        return Array.from(result)
    }""", helpers)
    # For 128 sRGB, round(255 * ((128/255+.055)/1.055)^2.4 / 4) = 14.
    check(samples == [128,0,0,255, 64,64,0,255, 0,128,0,255, 32,32,32,255, 14,14,14,255], samples)


def controls(page, work):
    check_sampling(page)
    original = capture(page)
    page.screenshot(path=work/"wide.png", full_page=True)
    page.focus("input")
    page.keyboard.press("End")
    check(page.is_disabled("#next") and capture(page) != original, "last camera")
    page.keyboard.press("Home")
    check(page.is_disabled("#prev"), "first camera")
    page.tap("#next")
    check(page.inner_text("output") == "2 / 25", "touch seek")
    page.tap("#prev")
    page.tap('[data-level="3"]')
    page.set_viewport_size({"width": 320, "height": 380})
    page.locator('[data-level="0"]').scroll_into_view_if_needed()
    check(page.evaluate("scrollY > 0 && document.documentElement.scrollWidth <= innerWidth"), "scroll")
    page.set_viewport_size({"width": 360, "height": 734})
    page.screenshot(path=work/"narrow.png", full_page=True)
    page.tap("summary")
    check(page.is_visible("pre") and page.evaluate("document.documentElement.scrollWidth <= innerWidth"),
          "readable credits")
    page.tap("summary")
    sample = capture(page)
    page.evaluate("""() => {
        window.ext = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        ext.loseContext()
    }""")
    page.wait_for_function('document.querySelector("input").disabled')
    page.evaluate("ext.restoreContext()")
    page.wait_for_function('!document.querySelector("input").disabled')
    check(capture(page) == sample, "restore changed the view")
    page.tap('[data-level="0"]')
    check(capture(page) != sample, "level switch")
    page.set_viewport_size({"width": 942, "height": 800})


def open_page(browser, path, issues):
    page = browser.new_page(offline=True, has_touch=True, viewport={"width": 942, "height": 800})
    uri = path.as_uri()
    page.on("request", lambda r: issues.append(r.url) if r.url != uri else None)
    page.on("pageerror", lambda e: issues.append(str(e)))
    page.goto(uri)
    page.wait_for_function('!document.querySelector("#notice").textContent.startsWith("Opening")')
    check(not page.is_disabled("input"), page.inner_text("#notice"))
    return page


def compare(browser, work):
    env = dict(os.environ, SDL_VIDEODRIVER="offscreen", LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS="2")
    env.pop("DISPLAY", None)
    notices = (work / "NOTICES.txt").read_text()
    check("Glasshouse · original meshes and textures" in notices and
          "Framewake contributors · MIT" in notices, "asset credit")
    check((Path(__file__).resolve().parents[2] / "LICENSE").read_text() in notices, "project licence")
    for name in ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"):
        check("Blood 0.0.25 / " + name in notices, name)
    issues, reference = [], {}
    worst, fraction = 0, 0
    for stem in ("garden", "raw"):
        page = open_page(browser, work/(stem+".html"), issues)
        check(page.text_content("pre") == notices, "embedded licences")
        if stem == "garden":
            controls(page, work)
        for level in ("0", "3"):
            native = subprocess.run([work/"route", work/(stem+".fws"), level], stdout=subprocess.PIPE,
                                    check=True, env=env, timeout=120).stdout
            check(len(native) == 25*BYTES, "missing native frames")
            page.click(f'[data-level="{level}"]')
            check(page.get_attribute(f'[data-level="{level}"]', "aria-pressed") == "true", "texture choice")
            page.focus("input")
            page.keyboard.press("Home")
            for frame in range(25):
                check(page.inner_text("output") == f"{frame+1} / 25", "camera position")
                a = native[frame*BYTES:(frame+1)*BYTES]
                b = capture(page)
                pair = tuple(hashlib.sha256(image).digest() for image in (a, b))
                if stem == "garden":
                    reference[level, frame] = pair
                    # Ignore alpha in the default framebuffers. Keep every RGB component.
                    delta = [abs(x-y) for i,(x,y) in enumerate(zip(a,b,strict=True)) if i%4 != 3]
                    mean = sum(delta)/len(delta)
                    above = sum(d>24 for d in delta)/len(delta)
                    check(mean < 2 and above < .02, (level,frame,mean,above))
                    worst, fraction = max(worst,mean), max(fraction,above)
                else:
                    check(pair == reference[level, frame], ("compression changed pixels",level,frame))
                if frame < 24:
                    page.keyboard.press("ArrowRight")
        page.close()
    check(not issues, issues)
    check(all(len({p[host] for p in reference.values()}) == 50 for host in range(2)), "repeated frame")
    print("25 poses at two texture sizes matched losslessly between raw and zlib on each device.")
    print("Linux vs Chrome", browser.version, "worst frame mean RGB error", worst, "fraction above 24", fraction)


if __name__ == "__main__":
    with sync_playwright() as p:
        chrome = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True,
                                    args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            compare(chrome, Path(sys.argv[1]).resolve())
        finally:
            chrome.close()
