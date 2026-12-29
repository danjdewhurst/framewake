"""Compare original Gantry observations with a private build of both revisions."""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


def cli(binary, *args, reject=False):
    result = subprocess.run([binary, *args], capture_output=True, timeout=30)
    if reject:
        assert result.returncode > 0 and not result.stdout, (args, result.returncode, result.stderr)
    elif result.returncode:
        raise RuntimeError((args, result.returncode, result.stderr))
    return result.stdout


def check(old, new, source, directory, *record):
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
    for binary, recording, revision in [(new, current, 2), (old, source, 1)]:
        evidence = directory / f"{revision}.gobs"
        observed = cli(binary, "--observe", recording)
        assert observed.startswith(b"GOBS")
        evidence.write_bytes(observed)
        cli(new, "--compare-observations", evidence, source, reject=True)
        lines = cli(new, "--compare-observations", evidence, current).decode().splitlines()
        assert lines[:3] == [
            f"Recorded simulation={revision}, course={revision}, grace=4.",
            "Current simulation=2, course=2, grace=4.",
            f"Compared boundaries 0 through {end}.",
        ], lines
        assert lines[6:] == ["Unpaired boundaries on left=0, right=0."], lines
        if revision == 2:
            assert lines[3:6] == ["Courier matched.", "Trace matched.", "Colliders matched."], lines
            continue

        # Input 36 launches the courier. Every incoming trace contains Rules.
        count = 1180 if source.suffix == ".gscn" else 1179
        assert lines[3] == f"Courier differences={count}, first=37, last={end}.", lines
        assert lines[4] == f"Trace differences={end}, first=1, last={end}.", lines
        assert lines[5] == f"Colliders differences={end+1}, first=0, last={end}, first ID=15.", lines


if __name__ == "__main__":
    folder, changed = (Path(arg).resolve() for arg in sys.argv[1:])
    with TemporaryDirectory() as temp:
        check(folder / "yardcli", changed, folder / "win.gtry", Path(temp), "--record", "4")
        check(folder / "yardcli", changed, folder / "delivered.gscn", Path(temp),
              "--record-scene", "12", "4")
