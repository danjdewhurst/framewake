"""Use the shipped, offline Studio page. Optionally compare the native CLI and capture synthetic frames."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zlib import crc32

from playwright.sync_api import expect, sync_playwright


def capture(page, name, directory):
    if directory:
        size = page.viewport_size
        page.screenshot(path=directory / f"After-{name}-{size['width']}x{size['height']}.png")


def number(page, field, value):
    control = page.locator("#desk" + field)
    control.fill(str(value))
    control.press("Enter")


def recording(page, action):
    # Space out synthetic presses. Chrome drops bursts above ten downloads
    # per second, including multiple requests for the same recording.
    with page.expect_download() as download:
        if action == "Shortcut":
            page.keyboard.press("Control+s", delay=110)
        else:
            page.locator("#desk" + action).click(delay=110)
    data = Path(download.value.path()).read_bytes()
    pair = action in ("Save", "Shortcut")
    assert data[:4] == (b"FWTR" if pair else b"FWRN")
    assert download.value.suggested_filename.endswith(".fwtrial" if pair else ".fwrn")
    return data


def evidence(page, touch=False):
    button = page.get_by_role("button", name="Export evidence", exact=True)
    with page.expect_download() as download:
        button.tap() if touch else button.click()
    report = json.loads(Path(download.value.path()).read_bytes())
    assert report == {"version": 1, "ok": True, "code": "ok", "message": "", "data": report["data"]}
    data = report["data"]
    at = int(page.locator("#deskAt").input_value())
    game = data["scene"]["game"].lower()
    assert download.value.suggested_filename == f"{game}-evidence-{at}.json"
    selected = data["selection"]
    assert selected["boundary"] == data["boundary"] == at
    assert selected["trial"] == (page.locator("#deskTrial").get_attribute("aria-pressed") == "true")
    assert selected["stop"] == json.loads(page.locator("#deskWatch").input_value())
    key = selected["entity"]
    expect(page.locator("#deskKey")).to_have_text(f"ID {key['birth_run']}.{key['serial']}")
    current = data["trial" if selected["trial"] else "original"]
    assert current["state"]["selection"] == selected
    if current["explanation"] is not None:
        assert current["explanation"]["input"] == current["state"]["input"]
        assert current["explanation"]["tick"] == at and current["explanation"]["boundary"] == at+1
    else:
        assert current["state"]["end"] == at and current["state"]["input"] is None
    expect(page.locator("#deskPlay")).to_have_attribute("aria-label", "Play")
    return data


def split_pair(data):
    assert data[:4] == b"FWTR" and int.from_bytes(data[4:8], "little") == 1
    assert int.from_bytes(data[-4:], "little") == crc32(data[:-4])
    middle = 16 + int.from_bytes(data[8:12], "little")
    end = middle + int.from_bytes(data[12:16], "little")
    return data[16:middle], data[middle:end], json.loads(data[end:-4])


def upload(page, data, control="#deskOpen"):
    with page.expect_file_chooser() as picker:
        page.locator(control).click()
    name = "game.fwtrial" if data[:4] == b"FWTR" else "take.fwrn"
    picker.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})


def layout(page):
    overflow = page.locator("#projectDesk").evaluate("""desk => {
        const boxes = [desk, ...desk.querySelectorAll("section, div, button, nav, header, table, th, td, code")];
        return boxes.filter(n => n.clientWidth && n.scrollWidth > n.clientWidth + 2)
            .map(n => [n.id || n.className, n.clientWidth, n.scrollWidth]);
    }""")
    assert not overflow, overflow
    expect(page.get_by_role("dialog", name="Projects")).to_be_visible()
    for button in page.locator("#projectDesk button:visible").all():
        assert button.aria_snapshot().strip().splitlines()[0].startswith('- button "'), button.aria_snapshot()


def visit(page, touch):
    expect(page.locator("#tick")).to_have_value("38")
    button = page.locator("#browseProjects")
    if not button.is_visible():
        menu = page.locator("#projectMenu")
        menu.tap() if touch else menu.click()
        button = page.locator("#menuProjects")
    button.tap() if touch else button.click()
    expect(page.locator("#projectDesk")).to_be_visible()
    expect(page.locator("#deskScrub")).to_be_focused()
    expect(page.locator("#deskAt")).to_have_value("18")
    expect(page.locator("#deskLength")).to_have_text("/ 124")
    expect(page.locator("#deskEntity")).to_have_text("Spirit")
    expect(page.locator("#deskFrame")).to_be_in_viewport(ratio=0.95)
    layout(page)


def pick(page, x, y, touch):
    frame = page.locator("#deskFrame")
    box = frame.bounding_box()
    native = frame.evaluate("c => [c.width, c.height]")
    xx = box["x"] + x * box["width"] / native[0]
    yy = box["y"] + y * box["height"] / native[1]
    (page.touchscreen.tap if touch else page.mouse.click)(xx, yy)


def command_line(page, wake):
    """Compare the same edits and rejected downloads through both hosts."""
    visit(page, False)
    with TemporaryDirectory(prefix="studio-cli-") as directory:
        def run(*args, code="ok"):
            output = subprocess.run([wake, "studio", *args], cwd=directory, env={}, timeout=10, capture_output=True)
            assert output.returncode == int(code != "ok") and not output.stderr, output
            reply = json.loads(output.stdout)
            assert reply["version"] == 1 and reply["code"] == code and reply["ok"] == (code == "ok"), reply
            return reply["data"]

        def edit(source, dest, field, kind, value, code="ok"):
            at = page.locator("#deskAt").input_value()
            data = run("inspect", source, at)
            # Standalone recordings reopen on the player. The form may be
            # editing a different subject, such as a lantern or a pier.
            name = page.locator("#deskEntity").inner_text()
            (entity,) = [item["id"] for group in data["scene"]["groups"] for item in group["subjects"]
                         if item["name"] == name]
            row = {"entity": entity, "field": field, "value": {kind: {"0": value}}}
            patch = source.with_suffix(".json")
            patch.write_text(json.dumps({"version": 1, "target": data["scene"]["version"], "boundary": int(at),
                                         "change": {"Fields": {"rows": [row]}}}))
            result = run("edit", source, patch, dest, code=code)
            number(page, f"Field{field}", value)
            return result

        def check_export(source, label):
            saved = source.read_bytes()
            paired = saved[:4] == b"FWTR"
            action = "Save" if paired else "DownloadOriginal"
            actual = evidence(page)
            at = str(actual["boundary"])
            folder = source.parent / (source.stem + "-" + label)
            expected = run("export", source, at, folder)
            assert json.loads((folder / "report.json").read_bytes())["data"] == expected
            inspected = run("inspect", source)["state"]
            assert expected["selection"] == inspected["selection"]
            if paired:
                assert (folder / "project.fwtrial").read_bytes() == saved
                assert inspected["summary"] == run("compare", source)["summary"]
            else:
                # A recording has no bookmark. Its stored selection starts
                # at zero, even when Studio exported a later observation.
                assert expected["selection"]["boundary"] == 0
                expected["selection"]["boundary"] = int(at)
            for side in ("original", "trial"):
                if expected[side] is None:
                    assert actual[side] is None and not (folder / (side + ".png")).exists()
                    continue
                state = expected[side]["state"]
                assert state["at"]["run"] == 1 and state["at"]["revision"] == 0
                # The two hosts disagree only on process-local stamp fields.
                live = actual[side]["state"]["at"]
                state["at"].update(run=live["run"], revision=live["revision"])
                if state["input"] is not None:
                    assert run("explain", source, at, side)["explanation"] == actual[side]["explanation"]
                else:
                    run("explain", source, at, side, code="unplayed")
            assert actual == expected
            assert recording(page, action) == saved == source.read_bytes()
            return actual

        games = page.locator("#deskGames")
        nodes = page.locator("#deskNodes")
        explain = page.locator("#deskExplain")
        table = page.locator("#deskExplanation table")
        for index, game, kind, value, end, short in [(1, "mote", "I32", 64, 124, 102),
                                                    (2, "crossing", "U32", 0, 341, 39)]:
            games.select_option(str(index))
            source = Path(directory) / (game + ".fwrn")
            original = recording(page, "DownloadOriginal")
            source.write_bytes(original)
            demo = Path(directory) / (game + "-demo.fwrn")
            run("record", game, demo)
            assert demo.read_bytes() == original
            mote = game == "mote"
            tick = 71 if mote else 29
            number(page, "At", tick)
            explain.press("Enter")
            expect(table).to_have_accessible_name(f"Tick {tick} → Boundary {tick+1} · Original selected")
            expect(table.get_by_role("columnheader")).to_have_text(["Recorded step", "Original"])
            expect(table).to_contain_text("64 / 64 · Lit now" if mote else "On press")
            check_export(source, "original")

            # An input edit starts with the same player bookmark in both
            # hosts, including the staged mask restored by Discard.
            turn = source.with_name(game + "-turn.fwtrial")
            patch = source.with_suffix(".json")
            mask = 1 if mote else 2
            patch.write_text(json.dumps({"version": 1, "target": run("inspect", source)["scene"]["version"],
                                         "boundary": tick, "change": {"Input": {"mask": mask}}}))
            run("edit", source, patch, turn)
            for name in (("Right", "Left") if mote else ("Jump",)):
                page.locator("#deskButtons").get_by_role("button", name=name).click()
            page.locator("#deskApplyInput").click()
            assert recording(page, "Save") == turn.read_bytes()
            data = check_export(turn, "input")
            assert data["trial"]["explanation"]["input"] == mask
            page.locator("#deskDiscard").click()
            expect(page.locator("#deskPending")).to_contain_text("Staged")
            page.locator("#deskClear").click()

            target, serial, field, level = ("Lantern 2", 12, 1, 220) if mote else ("Departure pier", 21, 3, 138)
            nodes.get_by_role("button", name=target).click()
            changed = source.with_name(game + "-level.fwtrial")
            result = edit(source, changed, field, "I32", level)
            expect(table.get_by_role("columnheader")).to_have_text(["Recorded step", "Original", "Trial"])
            expect(table).to_contain_text("2704 / 64 · Unchanged" if mote else "Jump support")
            browser = source.with_name(game + "-browser.fwtrial")
            browser.write_bytes(recording(page, "Save"))
            a, b, marks = split_pair(browser.read_bytes())
            left, right, cli_marks = split_pair(changed.read_bytes())
            assert a == left == original and b == right == recording(page, "DownloadTrial")
            assert marks != cli_marks
            for key in ("origin", "current"):
                assert cli_marks[key]["entity"] == {"birth_run": 1, "serial": 1}
                assert marks[key] == dict(cli_marks[key], entity={"birth_run": 1, "serial": serial})
            assert run("compare", browser)["summary"] == result["state"]["summary"]
            data = check_export(browser, "level")
            assert data["trial"]["state"]["summary"]["settings"][0]["before"]["entity"]["serial"] == serial

            # Preserve a neutral draft and a non-default breakpoint. The
            # saved trial still explains the recorded buttons on both sides.
            page.locator("#deskWatch").select_option(label="Lantern lit" if mote else "Jump")
            for button in page.locator("#deskButtons button").all():
                if button.get_attribute("aria-pressed") == "true":
                    button.click()
            expect(page.locator("#deskPending")).to_contain_text("Staged")
            expect(page.locator("#deskExplanation")).to_contain_text("Staged input (None) is excluded")
            browser.write_bytes(recording(page, "Save"))
            staged = check_export(browser, "staged")
            assert staged["selection"]["pending"] == 0 and staged["original"]["state"]["selection"]["pending"] is None
            assert staged["trial"]["explanation"] == data["trial"]["explanation"]
            page.locator("#deskOriginal").click()
            browser.write_bytes(recording(page, "Save"))
            locked = check_export(browser, "locked")
            assert not locked["selection"]["trial"] and locked["selection"]["pending"] is None
            page.locator("#deskDiscard").click()
            expect(page.locator("#deskEntity")).to_have_text(target)
            expect(page.locator("#deskAt")).to_have_value(str(tick))
            nodes.get_by_role("button", name="Spirit" if mote else "Courier").click()

            number(page, "At", end)
            trial = source.with_suffix(".fwtrial")
            result = edit(source, trial, 11, kind, value)
            fields = result["state"]["summary"]["observed"]["fields"]
            assert result["state"]["end"] == short and fields["unknown"] == end-short
            expect(page.locator("#deskAt")).to_have_value(str(short))
            expect(page.locator("#deskCoverage")).to_contain_text(f"{end-short} unpaired in Original (unknown)")
            pair = recording(page, "Save")
            assert pair == trial.read_bytes()
            expect(explain).to_be_disabled()
            expect(table).to_be_hidden()
            terminal = check_export(trial, "terminal")
            assert terminal["trial"]["explanation"] is None and terminal["original"]["explanation"]
            page.locator("#deskOriginal").click()
            explain.click()
            expect(page.locator("#deskExplanation")).to_contain_text(f"Trial ended at boundary {short}")
            number(page, "At", short+1)
            expect(page.locator("#deskExplanation")).to_contain_text(f"Trial did not reach boundary {short+1}")
            browser.write_bytes(recording(page, "Save"))
            tail = check_export(browser, "tail")
            assert tail["trial"] is None and tail["changed_pixels"] is None and tail["original"]["state"]["other"] is None
            run("inspect", browser, str(short+1), "trial", code="boundary")
            page.locator("#deskDiscard").click()
            upload(page, trial.read_bytes())
            expect(games).to_have_value(f"file{index}")
            expect(page.locator("#deskDiff .focus")).to_contain_text(f"Boundary {fields['first']}")

            # A valid checksum cannot make a different content revision compatible.
            for path, start, length in [(source, 0, len(original)), (trial, 16+len(original), len(split_pair(pair)[1]))]:
                wrong = bytearray(path.read_bytes())
                wrong[start+20:start+24] = (999).to_bytes(4, "little")
                end_crc = start + length - 4
                wrong[end_crc:end_crc+4] = crc32(wrong[start:end_crc]).to_bytes(4, "little")
                if start:
                    wrong[-4:] = crc32(wrong[:-4]).to_bytes(4, "little")
                bad = path.with_stem("other")
                bad.write_bytes(wrong)
                run("inspect", bad, code="incompatible")
                upload(page, bytes(wrong))
                expect(page.locator("#deskNotice")).to_contain_text("damaged")
                assert recording(page, "Save") == pair and bad.read_bytes() == wrong

            if game == "mote":
                nodes.get_by_role("button", name="Lantern 2").click()
                number(page, "Field1", 220)
                nodes.get_by_role("button", name="Lantern 1").click()
                field, invalid = 1, 90
            else:
                nodes.get_by_role("button", name="Departure pier").click()
                field, invalid = 3, 10
            current = Path(directory) / "current.fwtrial"
            before = recording(page, "Save")
            current.write_bytes(before)
            refused = Path(directory) / "refused.fwtrial"
            edit(current, refused, field, "I32", invalid, code="invalid")
            expect(page.locator("#deskNotice")).to_contain_text("game rejected")
            assert not refused.exists() and recording(page, "Save") == current.read_bytes() == before
            assert source.read_bytes() == recording(page, "DownloadOriginal") == original
            print(game, "browser and CLI agree on input and level edits, evidence, shortened trials and refusals", flush=True)


def keyboard(page, captures):
    visit(page, False)
    find = page.locator
    at, play, scrub = (find("#desk" + control) for control in ("At", "Play", "Scrub"))
    key = page.keyboard.press
    original = recording(page, "DownloadOriginal")
    scrub.focus()
    for stroke, position in [("ArrowRight", 19), ("ArrowLeft", 18), ("End", 124), ("Home", 0)]:
        key(stroke)
        expect(at).to_have_value(str(position))
    key("Space")
    expect(play).to_have_attribute("aria-label", "Pause")
    expect(at).not_to_have_value("0")
    key("p")
    expect(play).to_have_attribute("aria-label", "Play")
    key("p")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    expect(play).to_have_attribute("aria-label", "Play")
    paused = at.input_value()
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(at).to_have_value(paused)
    watch = find("#deskWatch")
    number(page, "At", 18)
    watch.select_option(label="Lantern lit")
    play.click()
    expect(at).to_have_value("26")
    expect(play).to_have_attribute("aria-label", "Play")
    expect(find("#deskEvent")).to_contain_text("Breakpoint at 26 · Lantern lit · Lantern 1")
    find("#deskRun").press("Enter")
    expect(at).to_have_value("72")
    capture(page, "Breakpoint", captures)
    watch.select_option(label="Spirit · Position X")
    find("#deskRun").click()
    expect(at).to_have_value("73")
    find("#deskPrev").click()
    expect(at).to_have_value("72")
    number(page, "At", 18)
    pick(page, 176, 136, False)
    expect(find("#deskEntity")).to_have_text("Lantern 2")
    expect(find("#deskValues output")).to_have_text("No")
    node = find("#deskNodes").get_by_role("button", name="Lantern 2")
    expect(node).to_have_attribute("aria-pressed", "true")
    group = find("#deskNodes summary").last
    group.press("Space")
    expect(node).to_be_hidden()
    group.press("Enter")
    node.press("Enter")

    number(page, "At", 71)
    for label in ("Right", "Left"):
        find("#deskButtons").get_by_role("button", name=label).press("Enter")
    expect(find("#deskPending")).to_contain_text("Staged")
    find("#deskApplyInput").press("Enter")
    first = find("#deskDiff .focus")
    expect(first).to_contain_text("Spirit · Position X")
    expect(first).to_have_attribute("aria-description", "Original 168. Trial 164.")
    expect(find("#deskCoverage")).to_contain_text("53 of 125")
    expect(find("#deskDiff")).to_contain_text("Tick 71")
    expect(find("#deskDiff")).to_contain_text("Right → Left")
    file = recording(page, "Shortcut")
    trial = recording(page, "DownloadTrial")
    assert trial != original and original + trial in file
    explain = find("#deskExplain")
    explain.press("Enter")
    expect(explain).to_have_attribute("aria-expanded", "true")
    table = find("#deskExplanation table")
    expect(table.get_by_role("row", name="Lantern 2 64 / 64 · Lit now 144 / 64 · Unchanged")).to_be_visible()
    expect(table.get_by_role("row", name="Played input Right Left")).to_be_visible()
    expect(find("#deskExplanation")).to_contain_text("actual download name")
    expect(find("#deskExplanation code")).to_have_text("wake studio export 'SAVED_FILE' 71 NEW_DIR")
    layout(page)
    key("Control+z")
    expect(find("#deskPending")).to_contain_text("Staged")
    expect(find("#deskSave")).to_be_disabled()
    staged = evidence(page)
    assert staged["selection"]["pending"] == 1 and staged["trial"] is None
    assert staged["original"]["explanation"]["input"] == 2
    expect(table.get_by_role("columnheader")).to_have_text(["Recorded step", "Original"])
    key("Control+Shift+z")
    assert recording(page, "Save") == file
    expect(table.get_by_role("columnheader")).to_have_text(["Recorded step", "Original", "Trial"])
    explain.press("Space")
    expect(explain).to_have_attribute("aria-expanded", "false")
    expect(table).to_be_hidden()
    first.press("Enter")
    expect(at).to_have_value("72")
    expect(find("#deskValues")).to_contain_text("168 → 164 px")
    find("#deskOriginal").click()
    expect(find("#deskEdit")).to_be_hidden()
    expect(find("#deskButtons button").first).to_be_disabled()
    find("#deskTrial").click()
    find("#deskCoverage button").click()
    expect(at).to_have_value("124")
    find("#deskDiscard").click()
    expect(at).to_have_value("71")
    expect(find("#deskEntity")).to_have_text("Lantern 2")
    expect(find("#deskPending")).to_contain_text("Staged")
    expect(find("#deskWatch option:checked")).to_have_text("Spirit · Position X")
    assert recording(page, "DownloadOriginal") == original
    find("#deskClear").click()
    find("#deskField1").fill("-1")
    find("#deskApply").click()
    assert not find("#deskField1").evaluate("input => input.validity.valid")
    expect(find("#deskSave")).to_be_disabled()
    number(page, "Field1", 220)
    expect(first).to_contain_text("Boundary 72")
    find("#deskNodes").get_by_role("button", name="Lantern 1").click()
    number(page, "Field1", 90)
    expect(find("#deskNotice")).to_contain_text("game rejected")
    expect(find("#deskEntity")).to_have_text("Lantern 1")
    expect(at).to_have_value("71")
    expect(find("#deskField1")).to_have_value("80")
    expect(find("#deskReset")).to_be_disabled()
    find("#deskDiscard").click()
    find("#deskNodes").get_by_role("button", name="Spirit").click()
    number(page, "Field11", 1)
    expect(first).to_contain_text("Boundary 26")
    find("#deskDiscard").click()
    assert recording(page, "DownloadOriginal") == original

    upload(page, file)
    expect(find("#deskGames")).to_have_value("file1")
    assert recording(page, "Save") == file
    upload(page, file[:-1])
    expect(find("#deskNotice")).to_contain_text("damaged")
    assert recording(page, "Save") == file
    find("#deskDiscard").click()
    expect(at).to_have_value("71")
    expect(find("#deskPending")).to_contain_text("Staged")
    assert recording(page, "DownloadOriginal") == original
    key("Escape")
    expect(find("#projectDesk")).to_be_hidden()
    expect(find("#tick")).to_have_value("38")
    upload(page, trial, "#open")
    expect(find("#deskGames")).to_have_value("file2")
    expect(at).to_have_value("0")
    assert recording(page, "DownloadOriginal") == trial
    for slot in range(3, 9):
        upload(page, file)
        expect(find("#deskGames")).to_have_value(f"file{slot}")
    upload(page, original)
    expect(find("#deskNotice")).to_contain_text("Eight files are open")
    expect(find("#deskGames")).to_have_value("file8")
    assert recording(page, "Save") == file
    find("#deskGames").select_option("file1")
    expect(find("#deskSave")).to_be_disabled()
    expect(find("#deskPending")).to_contain_text("Staged")


def overlap(page, touch):
    find = page.locator
    find("#deskNodes").get_by_role("button", name="Landing pier", exact=True).click()
    find("#deskField1").fill("20")
    number(page, "Field2", 210)
    find("#deskNodes").get_by_role("button", name="Departure pier", exact=True).click()
    frame = find("#deskFrame")
    frame.evaluate("c => c.scrollIntoView({block:'center'})")
    pick(page, 80, 212, touch)
    expect(find("#deskEntity")).to_have_text("Landing pier")
    find("#deskDiscard").click()
    find("#deskNodes").get_by_role("button", name="Courier").click()
    frame.evaluate("c => c.scrollIntoView({block:'center'})")


def harbour(page):
    find = page.locator
    choose = find("#deskGames")
    choose.select_option("2")
    at = find("#deskAt")
    expect(at).to_have_value("27")
    expect(find("#deskLength")).to_have_text("/ 341")
    expect(find("#deskEntity")).to_have_text("Courier")
    expect(find("#deskNodes button")).to_have_count(10)
    layout(page)
    overlap(page, False)
    find("#deskNodes").get_by_role("button", name="Beacon", exact=True).click()
    find("#deskField1").fill("198")
    number(page, "Field2", 200)
    find("#deskWatch").select_option(label="Landing")
    find("#deskRun").click()
    expect(at).to_have_value("50")
    expect(find("#deskEvent")).to_have_text("Breakpoint at 50 · Landing · Courier · Arrival · Courier")
    find("#deskDiscard").click()
    find("#deskNodes").get_by_role("button", name="Beacon", exact=True).press("Enter")
    expect(find("#deskOutside")).to_be_visible()
    find("#deskEnd").click()
    expect(find("#deskOutside")).to_be_hidden()
    expect(find("#deskOutline")).to_be_visible()
    number(page, "At", 27)
    find("#deskNodes").get_by_role("button", name="Courier").press("Enter")
    first = find("#deskDiff .focus")
    original = recording(page, "DownloadOriginal")
    find("#deskWatch").select_option(label="Left platform")
    find("#deskRun").click()
    expect(at).to_have_value("28")
    find("#deskWatch").select_option(label="Jump")
    find("#deskRun").click()
    expect(at).to_have_value("30")
    find("#deskPrev").click()
    jump = find("#deskButtons").get_by_role("button", name="Jump")
    expect(jump).to_have_attribute("aria-pressed", "true")
    jump.click()
    find("#deskApplyInput").click()
    expect(first).to_contain_text("Boundary 30")
    expect(find("#deskDiff")).to_contain_text("Tick 29")
    find("#deskDiscard").click()
    expect(at).to_have_value("29")
    expect(jump).to_have_attribute("aria-pressed", "false")
    find("#deskNodes").get_by_role("button", name="Departure pier").click()
    number(page, "Field3", 138)
    expect(first).to_contain_text("Boundary 28")
    find("#deskUndo").click()
    find("#deskField2").fill("201")
    number(page, "Field3", 10)
    expect(find("#deskNotice")).to_contain_text("game rejected")
    expect(find("#deskRedo")).to_be_enabled()
    expect(find("#deskField2")).to_have_value("200")
    expect(find("#deskField3")).to_have_value("132")
    expect(at).to_have_value("29")
    expect(find("#deskEntity")).to_have_text("Departure pier")
    expect(find("#deskPending")).to_contain_text("Staged")
    assert recording(page, "DownloadOriginal") == original
    find("#deskRedo").click()
    expect(find("#deskField3")).to_have_value("138")
    find("#deskDiscard").click()
    find("#deskNodes").get_by_role("button", name="Courier").click()
    number(page, "Field11", 0)
    expect(first).to_contain_text("Grace left")
    expect(first).to_have_attribute("aria-description", "Original 3. Trial 0.")
    expect(find("#deskRange")).to_have_text("Boundaries 0–39")
    expect(find("#deskCoverage")).to_contain_text("12 of 40")
    expect(find("#deskCoverage")).to_contain_text("302 unpaired in Original (unknown)")
    expect(find("#deskDiff")).to_contain_text("Boundary 30")
    expect(find("#deskDiff")).to_contain_text("Jump · Courier → None")
    first.click()
    expect(at).to_have_value("28")
    layout(page)
    find("#deskDiff button").nth(1).click()
    expect(at).to_have_value("30")
    expect(find("#deskValues")).to_contain_text("0 → 3 ticks")
    choose.select_option("1")
    expect(at).to_have_value("71")
    choose.select_option("2")
    expect(at).to_have_value("30")
    find("#deskDiscard").click()
    expect(at).to_have_value("29")
    expect(find("#deskPending")).to_contain_text("Staged")
    find("#deskEnd").click()
    expect(at).to_have_value("341")
    expect(find("#deskOutcome")).to_have_text("Arrived")
    assert recording(page, "DownloadOriginal") == original
    find("#deskBack").click()
    expect(find("#projectDesk")).to_be_hidden()
    expect(find("#tick")).to_have_value("38")


def touch_controls(page, captures):
    visit(page, True)
    find = page.locator
    capture(page, "Mote", captures)
    at = find("#deskAt")
    pick(page, 176, 136, True)
    expect(find("#deskEntity")).to_have_text("Lantern 2")
    find("#deskNext").tap()
    expect(at).to_have_value("19")
    bar = find("#deskScrub").bounding_box()
    page.touchscreen.tap(bar["x"] + bar["width"]/2, bar["y"] + bar["height"]/2)
    assert 60 <= int(at.input_value()) <= 64
    find("#deskPrev").tap()
    find("#deskWatch").select_option(label="Lantern lit")
    find("#deskPlay").tap()
    expect(at).to_have_value("72")
    expect(find("#deskPlay")).to_have_attribute("aria-label", "Play")
    expect(find("#deskValues output")).to_have_text("Yes")

    def panel(name):
        target = find("#desk" + name)
        button = find(f'#deskJump [aria-controls="desk{name}"]')
        if button.is_visible():
            button.tap()
            expect(target).to_be_focused()
        else:
            target.evaluate("e => e.scrollIntoView()")
        assert target.evaluate("""p => {
            const h = p.querySelector('h2').getBoundingClientRect();
            return p.contains(document.elementFromPoint(h.x + 5, h.y + 5));
        }"""), name

    panel("Tree")
    find("#deskNodes").get_by_role("button", name="Spirit").tap()
    panel("Input")
    find("#deskButtons button").first.tap()
    find("#deskApplyInput").tap()
    expect(find("#deskSave")).to_be_enabled()
    panel("Compare")
    expect(find("#deskDiff")).to_contain_text("Tick 72")
    find("#deskExplain").tap()
    expect(find("#deskExplanation table")).to_contain_text("Lantern 2")
    layout(page)
    data = evidence(page, touch=True)
    assert data["trial"]["state"]["summary"]["first_input"]["tick"] == 72
    find("#deskDiscard").tap()
    expect(find("#deskPending")).to_contain_text("Staged")
    find("#deskGames").select_option("2")
    expect(at).to_have_value("27")
    overlap(page, True)
    pick(page, 80, 210, True)
    expect(find("#deskEntity")).to_have_text("Departure pier")
    panel("Inspector")
    find("#deskField3").fill("10")
    find("#deskApply").tap()
    expect(find("#deskNotice")).to_contain_text("game rejected")
    expect(find("#deskField3")).to_have_value("132")
    expect(find("#deskSave")).to_be_disabled()
    find("#deskField3").fill("138")
    find("#deskApply").tap()
    panel("Compare")
    expect(find("#deskCoverage")).to_contain_text("23 of 342")
    find("#deskCoverage button").tap()
    expect(at).to_have_value("50")
    find("#deskDiscard").tap()
    expect(at).to_have_value("27")
    expect(find("#deskEntity")).to_have_text("Departure pier")
    panel("Tree")
    find("#deskNodes").get_by_role("button", name="Courier").tap()
    panel("Inspector")
    find("#deskField11").fill("0")
    find("#deskApply").tap()
    panel("Compare")
    expect(find("#deskCoverage")).to_contain_text("302 unpaired")
    first = find("#deskDiff .focus")
    first.tap()
    expect(at).to_have_value("28")
    expect(find("#deskValues")).to_contain_text("3 → 0 ticks")
    layout(page)
    find("#projectDesk").evaluate("d => d.scrollTop = 0")
    capture(page, "Crossing", captures)
    panel("Inspector")
    capture(page, "Inspector", captures)
    panel("Compare")
    capture(page, "Compare", captures)
    find("#deskNext").tap()
    panel("Compare")
    find("#deskExplain").tap()
    table = find("#deskExplanation table")
    expect(table.get_by_role("row", name="Jump support Grace Unsupported")).to_be_visible()
    expect(table.get_by_role("row", name="Jump On press No jump")).to_be_visible()
    expect(table.get_by_role("row", name="Buffer (ticks) 0 → 0 0 → 3")).to_be_visible()
    layout(page)
    capture(page, "Explanation", captures)
    command = find("#deskExplanation code")
    expect(find("#deskExplanation")).to_contain_text("actual download name")
    expect(command).to_have_text("wake studio export 'SAVED_FILE' 29 NEW_DIR")
    command.evaluate("e => e.scrollIntoView({block: 'center'})")
    expect(command).to_be_in_viewport()
    assert command.evaluate("""e => {
        const r = e.getBoundingClientRect()
        return document.elementFromPoint(r.x + 2, r.y + 2) === e
    }""")
    panel("Compare")
    data = evidence(page, touch=True)
    assert data["original"]["explanation"]["decision"]["support"] == "grace"
    assert data["trial"]["explanation"]["decision"]["support"] == "unsupported"
    find("#deskPrev").tap()
    find("#deskUndo").tap()
    expect(find("#deskSave")).to_be_disabled()
    find("#deskRedo").tap()
    expect(at).to_have_value("28")
    with page.expect_download() as download:
        find("#deskSave").tap()
    assert Path(download.value.path()).read_bytes()[:4] == b"FWTR"
    find("#deskDiscard").tap()
    expect(at).to_have_value("27")
    find("#deskBack").tap()
    expect(find("#tick")).to_have_value("38")


def delayed_open(browser):
    page = browser.new_page(viewport={"width": 1440, "height": 900}, offline=True)
    page.goto(Path("target/framewake.html").resolve().as_uri())
    expect(page.locator("#tick")).to_have_value("38")
    page.evaluate("""() => {
        const load = WebAssembly.instantiate
        WebAssembly.instantiate = async function(...args) {
            WebAssembly.instantiate = load
            document.documentElement.dataset.pending = "module"
            await new Promise(resolve => window.loadProjects = resolve)
            return load.apply(this, args)
        }
    }""")
    page.click("#browseProjects")
    expect(page.locator("html")).to_have_attribute("data-pending", "module")
    page.click("#play")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Pause")
    page.evaluate("loadProjects()")
    expect(page.locator("#projectDesk")).to_be_visible()
    expect(page.locator("#play")).to_have_attribute("aria-label", "Play")

    # A project switch, new selection or evidence request supersedes a
    # pending file. Both successful and failed late reads must stay silent.
    data = recording(page, "DownloadOriginal")
    hold = """data => {
        const bytes = Uint8Array.from(data)
        const slow = {size: bytes.length, arrayBuffer: () => new Promise(resolve => {
            window.acceptRead = () => resolve(bytes.buffer)
        })}
        window.slowFile = document.querySelector("#deskFile").onchange({target: {files: [slow]}})
    }"""
    finish = "() => { window.acceptRead(); return window.slowFile }"
    page.evaluate(hold, list(data))
    page.locator("#deskGames").select_option("2")
    page.evaluate(finish)
    expect(page.locator("#deskGames")).to_have_value("2")
    page.evaluate(hold, list(data[:-1]))
    number(page, "At", 29)
    page.evaluate(finish)
    expect(page.locator("#deskNotice")).to_be_hidden()
    page.evaluate(hold, list(data))
    page.click("#deskExplain")
    page.evaluate(finish)
    expect(page.locator("#deskExplanation")).to_contain_text("On press")
    page.evaluate(hold, list(data))
    exported = evidence(page)
    page.evaluate(finish)
    assert exported["scene"]["game"] == "Crossing" and exported["selection"]["boundary"] == 29
    page.evaluate(hold, list(data))
    assert recording(page, "DownloadOriginal") != data
    page.evaluate(finish)
    expect(page.locator("#deskGames")).to_have_value("2")
    expect(page.locator("#deskGames option")).to_have_count(2)

    # The editor and the project picker share the same navigation history.
    # Hold a real File read across opening the desk and returning to Editor.
    page.click("#deskBack")
    with page.expect_download() as saved:
        page.click("#save")
    document = Path(saved.value.path()).read_bytes()
    page.fill("#tick", "19")
    page.press("#tick", "Enter")
    for name, content in [("late.fwrn", data), ("late.fw.json", document), ("cause.fw.json", document)]:
        page.evaluate("""() => {
            const read = File.prototype.arrayBuffer
            File.prototype.arrayBuffer = async function() {
                File.prototype.arrayBuffer = read
                const bytes = await read.call(this)
                document.documentElement.dataset.pending = "file"
                return new Promise(resolve => window.finishRead = () => resolve(bytes))
            }
            delete document.documentElement.dataset.pending
            window.finishRead = null
        }""")
        with page.expect_file_chooser() as picker:
            page.click("#open")
        picker.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": content})
        expect(page.locator("html")).to_have_attribute("data-pending", "file")
        if name == "cause.fw.json":
            page.click("#projectMenu")
            page.click("#causeOpen")
            expect(page.locator("#causeInfo")).to_contain_text("Replayed here")
            page.keyboard.press("Escape")
            page.evaluate("async () => { finishRead(); await new Promise(requestAnimationFrame) }")
            expect(page.locator("#tick")).to_have_value("19")
            continue
        page.click("#browseProjects")
        page.locator("#deskGames").select_option("1")
        if name.endswith(".fwrn"):
            page.click("#deskBack")
        page.evaluate("async () => { finishRead(); await new Promise(requestAnimationFrame) }")
        expect(page.locator("#deskGames option")).to_have_count(2)
        if name.endswith(".json"):
            expect(page.locator("#projectDesk")).to_be_visible()
            page.click("#deskBack")
        expect(page.locator("#projectDesk")).not_to_be_visible()
        expect(page.locator("#tick")).to_have_value("19")
    page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path, nargs="?")
    parser.add_argument("--wake", type=Path)
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        print("Offline Chrome", browser.version, flush=True)
        delayed_open(browser)
        for width, height, touch in [(1440, 900, False), (390, 844, True), (320, 568, True),
                                     (568, 320, True), (768, 1024, True), (800, 768, True),
                                     (1024, 420, True), (1024, 768, True), (1440, 900, True), (390, 844, False)]:
            page = browser.new_page(viewport={"width": width, "height": height},
                                    has_touch=touch, is_mobile=touch, offline=True)
            page.set_default_timeout(4000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
            page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
            try:
                if width == 320:
                    page.add_init_script("delete Uint8Array.fromBase64")
                page.goto(Path("target/framewake.html").resolve().as_uri())
                if touch:
                    touch_controls(page, args.captures)
                else:
                    if args.wake and width == 1440:
                        command_line(page, args.wake.resolve())
                        page.reload()
                    # Leave a dirty edit behind the modal. Shortcuts in either
                    # game must not save or undo the existing editor project.
                    grace = page.locator("#rule-grace")
                    grace.fill("4")
                    grace.press("Enter")
                    expect(page.locator("#unsaved")).to_be_visible()
                    keyboard(page, args.captures)
                    harbour(page)
                    expect(grace).to_have_value("4")
                    expect(page.locator("#unsaved")).to_be_visible()
                    page.locator("#undo").click()
                    expect(grace).to_have_value("3")
                    expect(page.locator("#unsaved")).to_be_hidden()
                assert not errors, errors
                print(width, height, "touch" if touch else "keyboard", "passed", flush=True)
            finally:
                page.close()
        browser.close()


if __name__ == "__main__":
    main()
