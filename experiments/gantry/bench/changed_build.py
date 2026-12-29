"""Compare original Gantry observations with a private build of both revisions."""
from pathlib import Path
import re
import subprocess


def cli(binary, *args, reject=False):
    result = subprocess.run([binary, *args], capture_output=True, timeout=30)
    if reject:
        assert result.returncode > 0 and not result.stdout, (args, result.returncode, result.stderr)
    elif result.returncode:
        raise RuntimeError((args, result.returncode, result.stderr))
    return result.stdout


def check(folder, directory, web, revised_web, name, *record):
    old, new = folder / "yardcli", folder / "yardcli-next"
    source = folder / name
    current = directory / source.name
    data = cli(new, *record)
    current.write_bytes(data)
    original = source.read_bytes()
    # Only the revision words and trailing CRC may change, including for GSCN edits.
    assert data[:8] == original[:8] and data[16:-4] == original[16:-4]
    cli(new, "--inspect", source, "0", reject=True)
    cli(new, "--observe", source, reject=True)

    # This change still reaches the exit, but launches with a new velocity.
    inspection = cli(new, "--inspect", current, "37")
    assert b"velocity=(162000,209400,0)" in inspection, inspection
    end = int(re.search(rb" at boundary (\d+),", inspection)[1])
    assert end == 1286, inspection
    current_capture = cli(new, "--observe", current)
    for revision, observed in [(1, cli(old, "--observe", source)), (2, current_capture)]:
        evidence = directory / f"{revision}.gobs"
        assert observed.startswith(b"GOBS")
        evidence.write_bytes(observed)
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
        captured, report, *_ = revised_web(data, observed)
        if revision == 2:
            assert details == lines, details
            assert lines[3:6] == ["Courier matched.", "Trace matched.", "Colliders matched."], lines
            assert captured == observed and report == [end] + [0] * 26
            continue

        # Input 36 launches the courier. Every incoming trace contains Rules.
        # The moving lift carries the courier lower before launch.
        count, old_y = (1180, -1020) if source.suffix == ".gscn" else (1179, -7320)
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
