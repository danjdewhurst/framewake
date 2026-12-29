"""Reopen 0.38 Crossing, Tidewatch and Windpost downloads through the offline UI."""

import base64
import json

from playwright.sync_api import expect


def crossing(load, upload, download, old, current):
    player = load(old, "crossing.html")
    expect(player.locator("#primary:visible")).to_have_text("Start run")
    player.keyboard.down("ArrowRight")
    expect(player.locator("#result:visible")).to_have_text("Overboard!")
    player.keyboard.up("ArrowRight")
    fall = download(player, "#saveRun")
    assert json.loads(fall)["inputs"] == [2] * 39
    player.close()

    def recording(page):
        page.locator("#exportMenu").click()
        return download(page, "#recording")

    studio = load(old, "framewake.html")
    studio.locator("#rule-grace").fill("4")
    studio.locator("#rule-grace").press("Enter")
    studio.locator("#tick").fill("29")
    studio.locator("#tick").press("Enter")
    arrival = recording(studio)
    project = download(studio, "#save")
    assert json.loads(arrival)["rules"]["grace"] == 4
    studio.close()

    page = load(current, "framewake.html")
    upload(page, "#open", "fall.json", fall)
    expect(page.locator("#name:visible")).to_have_text("fall")
    expect(page.locator("#aEnd:visible")).to_have_text("Fell · 39")
    expect(page.locator("#bEnd:visible")).to_have_text("Fell · 39")
    pair = json.loads(download(page, "#save"))
    assert pair["original"] == pair["trial"] == json.loads(fall)
    page.locator("#projectMenu").click()
    upload(page, "#import", "arrival.json", arrival)
    expect(page.locator("#aEnd:visible")).to_have_text("Fell · 39")
    expect(page.locator("#bEnd:visible")).to_have_text("Arrived · 341")
    assert recording(page) == arrival
    page.locator("#projectMenu").click()
    upload(page, "#import", "broken.json", arrival[:-1])
    expect(page.locator("#notice:visible")).to_have_class("error")
    assert recording(page) == arrival
    page.locator("#original").click()
    assert recording(page) == fall

    upload(page, "#open", "jump.fw.json", project)
    expect(page.locator("#tick:visible")).to_have_value("29")
    expect(page.locator("#trial:visible")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#rule-grace:visible")).to_have_value("4")
    assert download(page, "#save") == project
    upload(page, "#open", "broken.fw.json", project[:-1])
    expect(page.locator("#notice:visible")).to_have_class("error")
    assert download(page, "#save") == project
    page.close()


def tidewatch(load, upload, download, old, current):
    def save(page):
        page.locator("#log").click()
        return download(page, "#save")

    def workshop(page):
        page.locator("#log").click()
        page.locator("#art").click()
        expect(page.locator("#sceneLabel:visible")).to_have_text("Gull Haven · Turn 03")

    def asset(page, button, name, data):
        upload(page, button, name, data)
        expect(page.locator("#savePack:visible")).to_be_enabled()
        expect(page.locator("#notice:visible")).to_contain_text("Changes applied")

    source = load(old, "tidewatch.html")
    for order in "NN.":
        source.locator(f'[data-order="{order}"]').click()
    expect(source.locator("#count:visible")).to_have_text("03")
    voyage = save(source)
    assert json.loads(voyage)["orders"] == "NN."
    workshop(source)
    # Re-export a visibly different sheet so keeping the default cannot pass.
    png = source.evaluate("""() => {
        const sheet = document.createElement('canvas')
        sheet.width = sheet.height = 96
        const pen = sheet.getContext('2d')
        pen.fillStyle = '#fac13e'
        pen.fillRect(0, 0, 96, 96)
        return sheet.toDataURL().split(',')[1]
    }""")
    asset(source, "#openPng", "tiles.png", base64.b64decode(png))
    sheet = download(source, "#savePng")
    source.locator("#effect").select_option(index=1)
    bell = download(source, "#saveWav")
    source.locator("#effect").select_option(index=0)
    asset(source, "#openWav", "bell.wav", bell)
    pack = download(source, "#savePack")
    source.close()

    page = load(current, "tidewatch.html")
    page.locator("#log").click()
    upload(page, "#open", "voyage.json", voyage)
    expect(page.locator("#count:visible")).to_have_text("03")
    expect(page.locator("#score:visible")).to_have_text("1 / 3")
    assert save(page) == voyage
    page.locator("#log").click()
    upload(page, "#open", "broken.json", voyage[:-1])
    expect(page.locator("#flash:visible")).to_contain_text("Invalid Tidewatch voyage")
    assert save(page) == voyage

    workshop(page)
    asset(page, "#openPng", "tiles.png", sheet)
    asset(page, "#openWav", "bell.wav", bell)
    assert download(page, "#savePack") == pack
    page.locator("#resetAsset").click()
    asset(page, "#openPack", "edited.twap", pack)
    upload(page, "#openPack", "broken.twap", pack[:-1])
    expect(page.locator("#notice:visible")).to_have_class("error")
    assert download(page, "#savePng") == sheet
    assert download(page, "#saveWav") == bell
    assert download(page, "#savePack") == pack
    page.locator("#closeArt").click()
    assert save(page) == voyage
    page.close()


def windpost(load, upload, download, old, current):
    def save(page, kind):
        page.locator("#save").click()
        return download(page, "#save" + kind)

    def art(page):
        page.locator("#open").click()
        page.locator("#openAssets").click()
        expect(page.locator("#day:visible")).to_be_enabled()

    source = load(old, "windpost.html")
    fall = save(source, "Route")
    source.locator("#hint").click()
    fixed = save(source, "Map")
    source.locator("#undo").click()
    source.locator("#keysTab").click()
    source.locator("#hint").click()
    early = save(source, "Keys")
    source.locator("#previousKeys").click()
    source.locator("#rulesTab").click()
    source.locator("#hint").click()
    grace = save(source, "Route")
    assert fall[8] == 3 and grace[8] == 5
    art(source)
    source.locator("#dusk").click()
    sheet = download(source, "#getSheet")
    clip = download(source, "#getClip")
    source.locator("#applyArt").click()
    dusk = save(source, "Assets")
    source.close()

    page = load(current, "windpost.html")

    def open_file(kind, name, data, valid=True):
        page.locator("#open").click()
        upload(page, "#open" + kind, name, data)
        if not valid:
            expect(page.locator("#importError:visible")).not_to_be_empty()
            page.keyboard.press("Escape")
        expect(page.locator("#importer")).to_be_hidden()

    open_file("Map", "fixed.fwtm", fixed)
    expect(page.locator("#bEnd:visible")).to_have_text("583")
    open_file("Map", "broken.fwtm", fixed[:-1], valid=False)
    assert save(page, "Map") == fixed
    page.locator("#undo").click()
    expect(page.locator("#bEnd:visible")).to_have_text("60")
    open_file("Keys", "early.keys", early)
    expect(page.locator("#bEnd:visible")).to_have_text("583")
    open_file("Keys", "long.keys", b"0" * 1801, valid=False)
    assert save(page, "Keys") == early

    # Open both sides, then replace Trial alone and check each side survives
    # a failed attempt to replace the entire workshop.
    open_file("Both", "grace.fwpr", grace)
    expect(page.locator("#aEnd:visible")).to_have_text("583")
    assert save(page, "Route") == grace
    open_file("Route", "fall.fwpr", fall)
    expect(page.locator("#bEnd:visible")).to_have_text("60")
    open_file("Route", "unsupported.fwpr", grace[:4] + b"\x02" + grace[5:], valid=False)
    open_file("Both", "broken.fwpr", grace[:-1], valid=False)
    assert save(page, "Route") == fall
    page.locator("#original").click()
    assert save(page, "Route") == grace

    art(page)
    upload(page, "#loadSheet", "courier.png", sheet)
    expect(page.locator("#artStatus:visible")).to_contain_text("Loaded the courier")
    upload(page, "#loadClip", "jump.wav", clip)
    expect(page.locator("#artStatus:visible")).to_contain_text("Loaded the jump")
    assert download(page, "#getSheet") == sheet
    assert download(page, "#getClip") == clip
    page.locator("#day").click()
    upload(page, "#loadPack", "dusk.wpap", dusk)
    expect(page.locator("#artStatus:visible")).to_contain_text("Loaded the sheet")
    upload(page, "#loadPack", "broken.wpap", dusk[:-1])
    expect(page.locator("#artStatus:visible")).to_have_class("error")
    page.locator("#applyArt").click()
    assert save(page, "Assets") == dusk
    assert save(page, "Route") == grace
    page.close()


def check_workshops(load, upload, download, old, current):
    crossing(load, upload, download, old, current)
    tidewatch(load, upload, download, old, current)
    windpost(load, upload, download, old, current)
