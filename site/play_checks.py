"""Exercise the offline 2D releases through their embedded controls."""

from playwright.sync_api import expect


def exercise(frame, slug):
    loc = frame.locator

    def shows(selector, text, timeout=5000):
        expect(loc(selector + ":visible")).to_have_text(text, timeout=timeout)

    if slug == "windpost":
        shows("#bEnd", "60")
        loc("#hint").click()
        shows("#aResult", "Fell")
        shows("#bResult", "Delivered")
        shows("#bEnd", "583")
        loc("#undo").click()
        shows("#bEnd", "60")

    elif slug == "firefly":
        loc("#primary").click()
        shows("#time", "Tick 144 / 144", timeout=15000)
        loc("#back").click()
        shows("#time", "Tick 143 / 144")
        loc("#next").click()
        shows("#time", "Tick 144 / 144")
        loc("#events").click()
        shows("#outcome", "Thorn hit")
        loc("#closeEvents").click()

    elif slug == "tidewatch":
        for order in "NN.":
            loc(f'[data-order="{order}"]').click()
        shows("#count", "03")
        shows("#score", "1 / 3")
        loc("#undo").click()
        shows("#count", "02")
        loc("#redo").click()
        shows("#count", "03")

    elif slug == "crossing":
        shows("#primary", "Start run")
        loc("#primary").focus()
        keyboard = frame.page.keyboard
        keyboard.down("ArrowRight")
        try:
            shows("#result", "Overboard!")
        finally:
            keyboard.up("ArrowRight")
        expect(loc("#detail:visible")).to_contain_text("39 ticks")
        loc("#watch").click()
        expect(loc("#detail:visible")).to_contain_text("Replay · 39 ticks")

    elif slug == "ledges":
        shows("#result", "Only B can jump")
        loc('[data-press="11"]').click()
        loc("#rules").click()
        shows("#when", "12")
        shows("#result", "B uses the buffered press")
        loc("#reset").click()
        shows("#result", "Only B can jump")

    elif slug == "mote":
        # An unfocused iframe starts paused. Restart also resumes the flight.
        loc("#restart").click()
        shows("#status", "Light the three lanterns")
        pond = loc(".pond canvas")
        # Hold the first lantern in the 320 × 180 pond until it lights.
        box = pond.bounding_box()
        pond.hover(position={"x": box["width"] * 76 / 320, "y": box["height"] * 80 / 180})
        mouse = frame.page.mouse
        mouse.down()
        try:
            shows("#status", "Two lanterns left")
        finally:
            mouse.up()
        loc("#restart").click()
        shows("#status", "Light the three lanterns")

    elif slug == "motion":
        shows("#result", "Grace changes at boundary 12")
        loc("#a").click()
        expect(loc("#cause:visible")).to_contain_text("no support")
        loc("#different").click()
        shows("#now", "13")
        shows("#pose tr:first-child td", ["(34, 13)", "(34, 8)"])
        loc("#first").click()
        shows("#now", "12")

    elif slug == "studio":
        shows("#bEnd", "Arrived · 341")
        grace = loc("#rule-grace")
        grace.fill("0")
        grace.press("Enter")
        shows("#bEnd", "Fell · 39")
        loc("#undo").click()
        shows("#aEnd", "Fell · 39")
        shows("#bEnd", "Arrived · 341")

    else:
        raise ValueError(f"Unknown game: {slug}")
