"""Reopen published flights and browser exports in the candidate downloads."""

import json
from struct import pack
from zlib import crc32

from playwright.sync_api import expect


def check_flights(load, upload, download, old, current):
    mote = load(current, "mote.html")
    mote.locator("#runs").click()
    far = (old / "far-lantern.mote").read_bytes()
    upload(mote, "#openRun", "far-lantern.mote", far)
    expect(mote.locator("#ruleDelta:visible")).to_have_text("Lantern 3 differs")
    expect(mote.locator("#verdict:visible")).to_have_text("Lanterns first differ at 124")
    mote.locator("#ruleInfo summary").click()
    expect(mote.locator("#ruleInfo tr.different td:visible")).to_have_text(["(284, 48)", "(280, 48)"])
    upload(mote, "#openRun", "truncated.mote", far[:-1])
    expect(mote.locator("#runError")).to_be_visible()
    assert download(mote, "#saveOriginal") == far
    replay = download(mote, "#saveReplay")
    upload(mote, "#openRun", "replay.mote", replay)
    expect(mote.locator("#ruleDelta:visible")).to_have_text("All match")
    expect(mote.locator("#verdict:visible")).to_have_text("All observations match")

    # As in the player test, remove the v2 settings and renew the v1 checksum.
    legacy = far[:4] + pack("<I", 1) + far[8:-43]
    legacy += pack("<I", crc32(legacy))
    upload(mote, "#openRun", "legacy.mote", legacy)
    expect(mote.locator("#ruleDelta:visible")).to_have_text("Not recorded")
    assert download(mote, "#saveOriginal") == legacy
    assert download(mote, "#saveReplay") == replay

    player = load(old, "firefly.html")
    player.locator("#primary").click()
    expect(player.locator("#time:visible")).to_have_text("Tick 144 / 144", timeout=15000)
    straight = download(player, "#save")
    assert json.loads(straight) == {"firefly": 1, "inputs": "." * 144}

    firefly = load(current, "firefly.html")

    def label(selector, text):
        # A clipped 1px screen-reader label still passes Playwright's :visible.
        expect(firefly.locator(f"{selector}:visible:not(.sr, .sr *)")).to_have_text(text)

    upload(firefly, "#open", "straight.json", straight)
    label("#time", "Tick 144 / 144")
    expect(firefly.locator("#status")).to_contain_text("lost")  # Screen reader
    firefly.locator("#events").click()
    label("#outcome", "Thorn hit")
    firefly.locator("#closeEvents").click()
    assist = (old / "firefly-assist.json").read_bytes()
    upload(firefly, "#open", "firefly-assist.json", assist)
    expect(firefly.locator("#pairCursor:visible")).to_have_value("138")
    label("#pairStep", "Tick 137 → 138")
    label("#firstChange code", "after.position.y")
    label("#firstChange strong", "104 → 102")
    firefly.locator("#closePair").click()
    upload(firefly, "#open", "invalid.json", b'{"firefly":1,"inputs":"U?"}')
    firefly.locator("#replace").click()
    expect(firefly.locator("#message:visible")).to_contain_text("Invalid")
    assert download(firefly, "#save") == straight

    lab = load(old, "ledges.html")
    lab.locator('[data-press="11"]').click()
    lab.locator("#rules").click()
    report = download(lab, "#save")
    lab.locator("#inspect").click()
    baseline = download(lab, "#saveA")
    buffered = download(lab, "#saveB")

    ledges = load(current, "ledges.html")
    upload(ledges, "#open", "buffer.json", report)
    expect(ledges.locator("#opened")).to_be_visible()
    expect(ledges.locator("#buffer:visible")).to_have_attribute("aria-pressed", "true")
    expect(ledges.locator("#when:visible")).to_have_text("12")
    expect(ledges.locator("#result:visible")).to_have_text("B uses the buffered press")
    upload(ledges, "#open", "truncated.json", report[:len(report) // 2])
    expect(ledges.locator("#error:visible")).to_contain_text("Could not verify")
    assert download(ledges, "#save") == report

    motion = load(current, "motion.html")

    upload(motion, "#open", "ledge.fwmr", baseline)
    expect(motion.locator("#filename:visible")).to_have_text("ledge.fwmr")
    upload(motion, "#compare", "trial.fwmr", buffered)
    expect(motion.locator("#result:visible")).to_have_text("Buffered press changes at boundary 12")
    expect(motion.locator("#cause:visible")).to_contain_text("uses a buffered press")
    upload(motion, "#compare", "truncated.fwmr", buffered[:-1])
    expect(motion.locator("#error:visible")).to_contain_text("previous view is still open")
    assert download(motion, "#save") == buffered
    motion.locator("#a").click()
    assert download(motion, "#save") == baseline
