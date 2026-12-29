"""Verify and run a trusted local Gantry build. The checksum does not establish trust."""

import argparse
import csv
import gzip
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

PACKAGE = "gantry-cli-experimental-linux-x86_64"
ARCHIVE = PACKAGE + ".tar.gz"
SAMPLES = Path("experiments/gantry/samples")
FILES = (
    "README.md", "LICENSE", "yardcli", "blood/LICENSE",
    "blood/THIRD-PARTY-NOTICES.md", "blood/UNICODE-LICENSE.txt",
    "fall.gtry", "win.gtry", "held.gscn", "delivered.gscn",
    "fall.gobs", "win.gobs", "held.gobs", "delivered.gobs",
)


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def unpack(output, root):
    paths = list(output.iterdir())
    require({p.name for p in paths} == {"SHA256SUMS", ARCHIVE}
            and all(p.is_file() and not p.is_symlink() for p in paths),
            "Expected only SHA256SUMS and " + ARCHIVE)
    data = (output / ARCHIVE).read_bytes()
    checksum = f"{hashlib.sha256(data).hexdigest()}  {ARCHIVE}\n"
    require((output / "SHA256SUMS").read_bytes() == checksum.encode(), "Invalid SHA256SUMS")

    directories = {PACKAGE, PACKAGE + "/blood"}
    files = {f"{PACKAGE}/{name}": name for name in FILES}
    remaining = directories.union(files)
    (root / "blood").mkdir()
    originals = {}
    payload = gzip.decompress(data)
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as archive:
        for member in archive:
            name = member.name
            require(name in remaining, f"Unexpected or repeated member: {name}")
            remaining.remove(name)
            if name in directories:
                require(member.isdir() and member.mode == 0o755, f"Invalid directory: {name}")
                continue
            local = files[name]
            mode = 0o755 if local == "yardcli" else 0o644
            require(member.isfile() and member.mode == mode and member.size > 0,
                    f"Invalid file: {name}")
            with archive.extractfile(member) as stream:
                originals[local] = stream.read()
            (root / local).write_bytes(originals[local])
            (root / local).chmod(mode)
        # A normal extractor stops at the first end marker. Do not look
        # past it for missing files or accept another archive after it.
        padding = payload[archive.offset:]
        require(len(padding) >= 1024 and len(padding) % 512 == 0 and not any(padding),
                "Invalid archive end marker or trailing data")
    require(not remaining, f"Missing members: {sorted(remaining)}")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).strip()
    guide = Path("release/gantry.md").read_bytes() + b"\nBuilt from `" + head + b"`.\n"
    require(originals["README.md"] == guide, "Wrong Gantry guide or source revision")
    require(originals["LICENSE"] == Path("LICENSE").read_bytes(), "Wrong project license")
    compiler = shutil.which("blood")
    require(compiler, "Install Blood 0.0.25 to verify its notices")
    notices = Path(compiler).resolve().parent
    for name in ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"):
        require(originals["blood/" + name] == (notices / name).read_bytes(),
                f"Wrong Blood notice: {name}")
    for name in ("fall.gtry", "win.gtry", "held.gscn"):
        require(originals[name] == (SAMPLES / name).read_bytes(), f"Wrong sample: {name}")
    return originals


def exercise(root, originals):
    def cli(*args, reject=False):
        result = subprocess.run(["./yardcli", *args], cwd=root, env={"PATH": "/nonexistent"},
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL if reject else None, timeout=10)
        if reject:
            require(result.returncode > 0 and not result.stdout, f"Expected clean rejection: {args}")
        else:
            result.check_returncode()
        return result.stdout

    def regenerate(name, *args):
        require(cli(*args) == originals[name], f"Cannot reproduce {name}")

    require(b"Original: grace=3 fell at boundary 91," in cli(), "Unexpected default run")
    regenerate("fall.gtry", "--record", "3")
    regenerate("held.gscn", "--record-scene", "12", "3")
    regenerate("win.gtry", "--retry", "fall.gtry", "4")
    regenerate("delivered.gscn", "--retry", "held.gscn", "4")
    held = cli("--inspect", "held.gscn", "13")
    require(b"Feet y=-3600. Deck 1 top y=-3600, next delta y=0." in held
            and b"Start support=1 delta=(0,0,0)" in held, "Lift moved at boundary 13")
    require(b"Colliders differences=79, first=13, last=91, first ID=1."
            in cli("--compare", "fall.gtry", "held.gscn"), "Unexpected lift edit")

    for name, grace, launch, buffer in [
            ("held.gscn", "0", "none", "3"), ("delivered.gscn", "1", "press", "0")]:
        trace = cli("--trace", name, "32", "37").decode("ascii")
        rows = list(csv.DictReader(io.StringIO(trace), delimiter="\t"))
        require([r["boundary"] for r in rows] == [str(i) for i in range(32, 38)],
                f"Unexpected trace interval: {name}")
        require(rows[-2]["grace"] == grace and rows[-1]["input"] == "36"
                and rows[-1]["press"] == "true" and rows[-1]["launch"] == launch
                and rows[-1]["buffer"] == buffer, f"Unexpected jump trace: {name}")

    def compare(left, right, end, changed=False):
        capture = Path(left).stem + ".gobs"
        report = cli("--compare", left, right)
        historical = cli("--compare-observations", capture, right)
        before = 3 if left in ("fall.gtry", "held.gscn") else 4
        after = 4 if changed else before
        header = (f"Recorded simulation=1, course=1, grace={before}.\n"
                  f"Current simulation=1, course=1, grace={after}.\n")
        require(historical == header.encode() + report, f"Reports disagree: {left}, {right}")
        details = (b"Courier first change at boundary 33, field=grace, recorded=3, current=4.\n"
                   b"Trace first change at boundary 1, field=rules.grace, recorded=3, current=4.\n")
        require(cli("--explain-observations", capture, right) == historical + (details if changed else b""),
                f"Unexpected first change: {left}, {right}")
        differences = ("Courier matched.\nTrace matched.\n" if not changed else
                       f"Courier differences={end - 32}, first=33, last={end}.\n"
                       f"Trace differences={end}, first=1, last={end}.\n")
        expected = (f"Compared boundaries 0 through {end}.\n{differences}Colliders matched.\n"
                    f"Unpaired boundaries on left=0, right={1286 - end if changed else 0}.\n")
        require(report == expected.encode(), f"Unexpected comparison: {left}, {right}")

    for failed, retry, end in (("fall.gtry", "win.gtry", 91), ("held.gscn", "delivered.gscn", 92)):
        for name, boundary in ((failed, end), (retry, 1286)):
            regenerate(Path(name).stem + ".gobs", "--observe", name)
            outcome = "grace=3 fell" if name == failed else "grace=4 powered the exit"
            mask = 0 if name == failed else 31
            final = f"Final: {outcome} at boundary {boundary}, cell mask={mask}, controls=1286"
            require(final.encode() in cli("--inspect", name, str(boundary)).splitlines(),
                    f"Wrong outcome: {name}")
            compare(name, name, boundary)
        compare(failed, retry, end, changed=True)

    (root / "bad.gobs").write_bytes(originals["held.gobs"][:-1])
    for command in ("--compare-observations", "--explain-observations"):
        cli(command, "bad.gobs", "held.gscn", reject=True)
        cli(command, "held.gobs", "fall.gtry", reject=True)
    (root / "bad.gscn").write_bytes(originals["held.gscn"][:-1])
    cli("--retry", "bad.gscn", "4", reject=True)
    cli("--retry", "held.gscn", "9", reject=True)
    for name, data in originals.items():
        require((root / name).read_bytes() == data, f"Modified input: {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    output = parser.parse_args().output_dir
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        originals = unpack(output, root)
        exercise(root, originals)
    print(f"Verified {ARCHIVE}")
