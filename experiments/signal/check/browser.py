"""Drive the standalone file as a user would, separately from the timing probe."""

from reference import check


def offline(browser, path, issues, refuse=False, early_loss=False):
    page = browser.new_page(offline=True, viewport={"width": 1440, "height": 926})
    page.set_default_timeout(15000)
    uri = path.as_uri()
    page.on("request", lambda r: issues.append(r.url) if r.url != uri else None)
    page.on("pageerror", lambda error: issues.append(str(error)))
    # A real context and real shaders, with one optional failed allocation.
    page.add_init_script("""
        const proto = WebGL2RenderingContext.prototype
        const status = proto.checkFramebufferStatus
        proto.checkFramebufferStatus = function(target) {
            const value = status.call(this,target)
            if (!window.refuseTarget && !(this.drawingBufferWidth > window.limit)) return value
            window.refuseTarget = false
            return this.FRAMEBUFFER_INCOMPLETE_ATTACHMENT
        }
        window.refuseTarget = %s
    """ % ("true" if refuse else "false"))
    if isinstance(early_loss, str):
        page.add_init_script("""
            const proto = WebGL2RenderingContext.prototype
            const first = "%s"
            const original = proto[first]
            proto[first] = function(...args) {
                proto[first] = original
                const loss = this.getExtension("WEBGL_lose_context")
                this.canvas.addEventListener("webglcontextlost", event => {
                    window.handled = event.defaultPrevented
                    if (window.handled) setTimeout(() => loss.restoreContext(),25)
                }, {once:true})
                loss.loseContext()
                return original.apply(this,args)
            }
        """ % early_loss)
    elif early_loss:
        page.add_init_script("""
            const instantiate = WebAssembly.instantiate
            WebAssembly.instantiate = async function(...args) {
                const c = document.querySelector("canvas")
                const loss = c.getContext("webgl2").getExtension("WEBGL_lose_context")
                await new Promise(resolve => {
                    c.addEventListener("webglcontextlost",event => {
                        window.handled = event.defaultPrevented
                        if (window.handled) setTimeout(() => loss.restoreContext(),25)
                        resolve()
                    },{once:true})
                    loss.loseContext()
                })
                return instantiate.apply(this,args)
            }
        """)
    page.goto(uri)
    return page


def ready(page):
    page.wait_for_function("document.body.dataset.ready || !document.getElementById('notice').hidden")
    check(not page.is_visible("#notice"), page.inner_text("#notice"))


def size(page, width, height):
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_function("""() => {
        const canvas = document.querySelector("canvas")
        return canvas.width === Math.min(1920,canvas.clientWidth) &&
               canvas.height === Math.round(canvas.width*9/16)
    }""")
    overflow = page.evaluate("""() => {
        const items = document.querySelectorAll("body,header,.player,.tools,.modes,.transport,aside,button")
        return [...items].filter(x=>x.scrollWidth>x.clientWidth+1).map(x=>x.id||x.className||x.nodeName)
    }""")
    check(not overflow, ("horizontal overflow", width, height, overflow))


def exercise(browser, path, evidence, issues):
    page = offline(browser, path, issues)
    ready(page)
    frame = lambda: page.locator("canvas").evaluate("canvas => canvas.toDataURL()")
    mode = lambda number: page.click(f'[data-mode="{number}"]')
    selected = lambda number: page.get_attribute(f'[data-mode="{number}"]', 'aria-pressed') == "true"
    tick = lambda: int(page.inner_text("#tick"))

    def capture(name):
        page.mouse.move(0, 0)
        page.evaluate("document.activeElement.blur()")
        page.screenshot(path=evidence/(name+".png"), full_page=True, caret="hide")

    size(page, 1440, 926)
    check(tick() == 42 and selected(0) and page.inner_text("#title") == "Clearance", "Gantry preset")
    original = frame()
    mode(3)
    check("Single pass" in page.inner_text("#resources") and page.is_disabled("#side"), "Off")
    capture("gantry-before")
    page.evaluate("window.refuseTarget = true")
    mode(0)
    page.wait_for_selector("#retry")
    check(selected(3), "failed enable changed selected mode")
    page.click("#retry")
    check(selected(0) and frame() == original, "retry did not restore monitor")
    capture("gantry-after")
    page.click("#next")
    check(tick() == 43 and frame() != original, "next tick")
    page.focus("canvas")
    page.keyboard.press("ArrowLeft")
    check(tick() == 42 and frame() == original, "rewind")
    page.keyboard.press("m")
    check(frame() != original, "move monitor")
    page.click("#side")
    check(frame() == original, "return monitor")
    mode(1)
    colour = frame()
    check(page.is_disabled("#focus") and colour != original, "raw camera")
    mode(2)
    depth = frame()
    check(depth not in (colour, original), "depth")
    page.press("#focus", "End")
    check(page.inner_text("#metres") == "10.0 m" and frame() != depth, "depth range")

    page.press("#tape", "End")
    check(tick() == 1286 and page.is_disabled("#next"), "end")
    page.focus("canvas")
    page.keyboard.press("Space")
    page.wait_for_function("Number(document.getElementById('tick').value) > 0 && "
                           "Number(document.getElementById('tick').value) < 1286")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    check(page.get_attribute("#play", "aria-label") == "Play", "blur did not pause")
    stopped = tick()
    page.click("#play")
    page.wait_for_function("t => Number(document.getElementById('tick').value) > t", arg=stopped)
    page.click("#play")
    page.press("#tape", "Home")
    check(tick() == 0 and page.is_disabled("#prev"), "start")
    page.click('[data-game="1"]')
    check(tick() == 275 and selected(0) and page.inner_text("#title") == "Tidelines", "Skyhook preset")
    for w, h in [(1230, 780), (1024, 768), (820, 540), (621, 580), (320, 715), (390, 844)]:
        size(page, w, h)
    mode(3)
    capture("skyhook-before")
    mode(0)
    capture("skyhook-after")
    page.click("#edit")
    page.locator("#apply").scroll_into_view_if_needed()
    check(page.evaluate("window.scrollY > 0"), "mobile editor scroll")
    page.keyboard.press("Escape")
    page.evaluate("window.scrollTo(0,0)")

    # Refuse a resize. Retain the old buffer until Retry commits the new size.
    previous = frame()
    page.evaluate("window.refuseTarget = true")
    page.set_viewport_size({"width": 1440, "height": 926})
    page.wait_for_selector("#retry")
    check(frame() == previous and "framebuffer" in page.inner_text("#notice"), "failed resize")
    page.click("#retry")
    size(page, 1440, 926)
    page.click("#edit")
    size(page, 1440, 926)
    capture("editor")
    default = frame()
    original_code = page.input_value("#source")
    edit = "vec3 shade(vec3 colour, float d, vec2 uv) { return 1.0 - colour; }"
    page.fill("#source", edit)
    page.press("#source", "Control+Enter")
    custom = frame()
    check(custom != default and "applied" in page.inner_text("#feedback"), "apply")
    for shader, diagnostic in [("vec3 shade(broken", "fragment"),
                               ("uniform float extra;\n"+edit.replace("1.0", "extra"), "extra"),
                               (" ", "Reset"), (" " * 16384 + edit, "16384")]:
        page.fill("#source", shader)
        page.click("#apply")
        check(diagnostic in page.inner_text("#feedback") and frame() == custom, "rejected "+diagnostic)
    mode(3)
    mode(0)
    check(frame() == custom, "failed edit lost good effect")

    page.evaluate("""() => {
        window.loss = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        window.loss.loseContext()
    }""")
    page.wait_for_function("document.getElementById('notice').textContent.includes('lost')")
    check(page.evaluate("document.querySelector('.transport').inert"), "controls active during loss")
    page.evaluate("window.refuseTarget = true; window.loss.restoreContext()")
    page.wait_for_selector("#retry")
    check("framebuffer" in page.inner_text("#notice"), "refused restore")
    page.click("#retry")
    page.wait_for_selector("#notice", state="hidden")
    check(tick() == 275 and frame() == custom, "context recovery")
    page.click('[data-game="0"]')
    check(page.input_value("#source") != edit, "edit crossed games")
    page.click('[data-game="1"]')
    check(frame() == custom and page.input_value("#source") == edit, "lost edit")
    page.click("#reset")
    check(frame() == default and page.input_value("#source") == original_code, "reset")
    page.close()

    page = offline(browser, path, issues, refuse=True)
    ready(page)
    check(selected(3) and "framebuffer" in page.inner_text("#feedback"), "first allocation fallback")
    page.click("#next")
    check(tick() == 43, "game after fallback")
    mode(0)
    check(selected(0) and "Target" in page.inner_text("#resources"), "re-enable after fallback")
    check(not page.inner_text("#feedback"), "stale allocation error")
    page.close()

    for at in (True, "createProgram", "createFramebuffer", "drawArrays"):
        page = offline(browser, path, issues, early_loss=at)
        page.wait_for_function("window.handled !== undefined")
        check(page.evaluate("window.handled"), ("unhandled loss", at))
        page.wait_for_function("document.body.dataset.ready")
        check(tick() == 42 and selected(0) and frame() == original, ("first view after early loss", at))
        page.close()

    page = offline(browser, path, issues)
    ready(page)
    size(page, 1280, 760)
    mode(3)
    direct = frame()
    page.evaluate("window.limit = 600")
    mode(0)
    page.click("#retry")
    page.wait_for_selector("#keep")
    capture("refused")
    page.click("#keep")
    check(selected(3) and frame() == direct, "could not cancel repeated failure")
    mode(0)
    page.wait_for_selector("#retry")
    page.set_viewport_size({"width": 390, "height": 750})
    page.click("#retry")
    size(page, 390, 750)
    check(selected(0) and not page.is_visible("#notice"), "retry ignored smaller viewport")
    page.evaluate("""() => {
        const proto = WebGL2RenderingContext.prototype, create = proto.createProgram
        proto.createProgram = function() { proto.createProgram = create; return null }
    }""")
    mode(3)
    page.wait_for_selector("#retry")
    page.set_viewport_size({"width": 540, "height": 750})
    # Allow the blocked resize observer to run before retrying.
    page.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    page.click("#retry")
    size(page, 540, 750)
    check(selected(3) and not page.is_visible("#notice"), "single pass kept stale dimensions")
    page.close()
