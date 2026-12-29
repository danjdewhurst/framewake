"""Compare original Gantry observations with a private build of both revisions."""
from struct import pack
import re
import subprocess

from observed_cli import corrupt_last_row, scene_bytes, seal


def cli(binary, *args, reject=False):
    result = subprocess.run([binary, *args], capture_output=True, timeout=30)
    if reject:
        assert result.returncode > 0 and not result.stdout, (args, result.returncode, result.stderr)
    elif result.returncode:
        raise RuntimeError((args, result.returncode, result.stderr))
    return result.stdout


def replay(new, evidence, original):
    data = cli(new, "--replay-observations", evidence)
    original = scene_bytes(original)
    assert data == seal(original[:8] + pack("<II", 2, 2) + original[16:-4])
    return data


def changed_end(old, new, directory, tape):
    # At boundary 37 the revised jump has raised both corners by ten units.
    # Place a vent between the two head heights during takeoff, or between
    # the two foot heights just after it. The old route ends at 38 in both.
    scene = directory / "vent.gscn"
    capture = directory / "vent.gobs"
    for at, y, left, right in [(36, 57485, 1, 0), (37, -7316, 0, 1248)]:
        vent = pack("<7I9i", at, 1, 24, 3, 0, 1, 0xffffffff,
                    80000, y, -10000, 120000, y+1, 10000, 0, 0, 0)
        recipe = seal(b"GSCN" + tape[4:24] + pack("<I", 1) + tape[24:-4] + vent)
        scene.write_bytes(recipe)
        capture.write_bytes(cli(old, "--observe", scene))
        if left:
            # Only the old run reaches the vent at boundary 38.
            expected = cli(old, "--trace", scene, "37", "38")
            assert cli(new, "--trace-observations", capture, "37", "38") == expected
            fields = cli(new, "--inspect-observations", capture, "38").splitlines()
            assert b"Courier tick.low=38" in fields and b"Courier status=2" in fields, fields
        scene.write_bytes(replay(new, capture, recipe))
        report = cli(new, "--compare-observations", capture, scene)
        assert f"Compared boundaries 0 through {38-left}.".encode() in report
        assert report.endswith(f"Unpaired boundaries on left={left}, right={right}.\n".encode())
        if left:
            # Boundary 38 has no partner. Its delta must still be valid.
            capture.write_bytes(corrupt_last_row(capture.read_bytes(), recipe, 38))
            cli(new, "--trace-observations", capture, "0", "0", reject=True)
            cli(new, "--inspect-observations", capture, "0", reject=True)
            cli(new, "--replay-observations", capture, reject=True)
            # The revised run stops before input 37. Never discard its edit.
            scene.write_bytes(recipe)
            scene.write_bytes(cli(old, "--edit", scene, "37", "remove", "16"))
            capture.write_bytes(cli(old, "--observe", scene))
            cli(new, "--replay-observations", capture, reject=True)


def check(folder, directory, web, revised_web, name, *record):
    old, new = folder / "yardcli", folder / "yardcli-next"
    source = folder / name
    current = directory / f"{source.stem}-replayed.gscn"
    original = source.read_bytes()
    prior = directory / "1.gobs"
    prior.write_bytes(cli(old, "--observe", source))
    data = replay(new, prior, original)
    current.write_bytes(data)

    fresh = cli(new, *record)
    # Only the revision words and trailing CRC may change, including for GSCN edits.
    assert fresh == seal(original[:8] + pack("<II", 2, 2) + original[16:-4])
    cli(new, "--inspect", source, "0", reject=True)
    cli(new, "--observe", source, reject=True)

    if source.suffix == ".gscn":
        # The held lift stops at 92. Change an unused control and discard
        # the custom scene before recovering its ordered remove/spawn pair.
        body = bytearray((folder / "held.gscn").read_bytes()[:-4])
        body[28 + 1285] ^= 1
        custom = directory / "custom.gscn"
        edited = seal(body)
        custom.write_bytes(edited)
        saved = directory / "custom.gobs"
        saved.write_bytes(cli(old, "--observe", custom))
        custom.unlink()
        custom.write_bytes(replay(new, saved, edited))
        cli(new, "--compare-observations", saved, custom)
    else:
        changed_end(old, new, directory, original)

    # This change still reaches the exit, but launches with a new velocity.
    inspection = cli(new, "--inspect", current, "37")
    assert b"velocity=(162000,209400,0)" in inspection, inspection
    end = int(re.search(rb" at boundary (\d+),", inspection)[1])
    assert end == 1286, inspection
    current_capture = cli(new, "--observe", current)
    latest = directory / "2.gobs"
    latest.write_bytes(current_capture)
    for revision, evidence in [(1, prior), (2, latest)]:
        observed = evidence.read_bytes()
        assert observed.startswith(b"GOBS")
        cli(new, "--compare-observations", evidence, source, reject=True)
        cli(new, "--explain-observations", evidence, source, reject=True)
        lines = cli(new, "--compare-observations", evidence, current).decode().splitlines()
        details = cli(new, "--explain-observations", evidence, current).decode().splitlines()
        assert details[:7] == lines, details
        assert lines[:3] == [
            f"Recorded simulation={revision}, course={revision}, grace=4.",
            "Current simulation=2, course=2, grace=4.",
            f"Compared boundaries 0 through {end}.",
        ], lines
        assert lines[6:] == ["Unpaired boundaries on left=0, right=0."], lines
        captured, report, *_ = revised_web(fresh, observed)
        if revision == 2:
            assert details == lines, details
            assert lines[3:6] == ["Courier matched.", "Trace matched.", "Colliders matched."], lines
            assert captured == observed and report == [end] + [0] * 26
            continue

        # Input 36 launches the courier. Every incoming trace contains Rules.
        # The moving lift carries the courier lower before launch.
        count, old_y = (1180, -1020) if source.suffix == ".gscn" else (1179, -7320)
        expected = cli(old, "--trace", source, "31", "38")
        assert cli(new, "--trace-observations", prior, "31", "38") == expected
        fields = cli(new, "--inspect-observations", prior, "37").splitlines()
        assert {
            f"Courier bounds.lo.y={old_y}".encode(), b"Courier velocity.y=208800",
            b"Trace input.x=1", b"Trace input.z=0", b"Trace input.jump=1",
            b"Trace rules.jump_speed=216000", b"Collider 15 bounds.hi.x=4888800",
        }.issubset(fields), fields
        new_y = old_y + 10  # 600 extra units per second, integrated for one tick.
        previous, equal, *_ = web(original)
        assert previous == observed and equal == [end] + [0] * 26
        assert captured == current_capture and report == [
            end, 0, 0, 37, end, count, 1, 1, end, end, 1, 0, end, end + 1, 15,
            1, 3, old_y & 0xffffffff, new_y & 0xffffffff,
            66, 3, 216000, 216600, 9, 3, 4888800, 4892400,
        ], report
        assert details[7:] == [
            f"Courier first change at boundary 37, field=bounds.lo.y, recorded={old_y}, current={new_y}.",
            "Trace first change at boundary 1, field=rules.jump_speed, recorded=216000, current=216600.",
            "Collider 15 first change at boundary 0, field=bounds.hi.x, recorded=4888800, current=4892400.",
        ], details
        assert lines[3] == f"Courier differences={count}, first=37, last={end}.", lines
        assert lines[4] == f"Trace differences={end}, first=1, last={end}.", lines
        assert lines[5] == f"Colliders differences={end+1}, first=0, last={end}, first ID=15.", lines
