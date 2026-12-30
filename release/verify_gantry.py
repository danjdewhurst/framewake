"""Verify and run a trusted local Gantry build. The checksum does not establish trust."""

import argparse
import csv
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import zlib

import build

PACKAGE = "gantry-cli-experimental-linux-x86_64"
ARCHIVE = PACKAGE + ".tar.gz"
SAMPLES = Path("experiments/gantry/samples")
BINARIES = ("yardcli", "deckcli")
PACKS = ("original.pack", "visual.pack", "trial.pack")
FILES = (
    "README.md", "LICENSE", *BINARIES, "blood/LICENSE",
    "blood/THIRD-PARTY-NOTICES.md", "blood/UNICODE-LICENSE.txt",
    "fall.gtry", "win.gtry", "held.gscn", "delivered.gscn",
    "fall.gobs", "win.gobs", "held.gobs", "delivered.gobs",
    *PACKS, "original.gscn", "trial.gscn", "original.gobs", "trial.gobs",
    "early.gtry", "held-early.gscn", "landing.gscn",
    "early.gobs", "held-early.gobs", "landing.gobs", "edge.fjmp",
    "catch.gscn", "catch.gobs", "to-deck2.bin", "touchdown.gscn", "touchdown.gobs",
    "forward.bin", "no-jump.gscn", "no-jump.gobs",
)


def check_binary(binary):
    build.check_glibc(binary)
    header = build.output("readelf", "-hW", binary)
    if not re.search(r"Class:\s+ELF64", header) or not re.search(
            r"Machine:\s+Advanced Micro Devices X86-64", header):
        raise SystemExit("Expected a Linux x86-64 binary")
    dynamic = build.output("readelf", "-dW", binary)
    needed = set(re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic))
    if not needed or needed - {"libc.so.6", "libm.so.6"} or re.search(r"\((RUNPATH|RPATH)\)", dynamic):
        raise SystemExit(f"Unexpected Gantry library requirements or search paths: {needed}")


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
            mode = 0o755 if local in BINARIES else 0o644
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
    manifest = Path("experiments/assets3d/fixtures/SHA256SUMS").read_text().splitlines()
    for name in PACKS:
        digest = hashlib.sha256(originals[name]).hexdigest()
        require(f"{digest}  {name}" in manifest, f"Wrong deck pack: {name}")
    for binary in BINARIES:
        check_binary(root / binary)
    return originals


def exercise(root, originals):
    def cli(*args, tool="yardcli", reject=False):
        inputs = {root / arg: (root / arg).read_bytes() for arg in args
                  if reject and (root / arg).is_file()}
        result = subprocess.run(["./" + tool, *args], cwd=root, env={"PATH": "/nonexistent"},
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE if reject else None, timeout=10)
        if reject:
            require(result.returncode == 1 and result.stderr and not result.stdout,
                    f"Expected clean rejection: {args}")
            for path, data in inputs.items():
                require(path.read_bytes() == data, f"Modified rejected input: {path.name}")
        else:
            result.check_returncode()
        return result.stdout

    def regenerate(name, *args):
        require(cli(*args) == originals[name], f"Cannot reproduce {name}")

    def check_capture(name, end):
        capture = Path(name).stem + ".gobs"
        regenerate(capture, "--observe", name)
        scene = originals[name]
        if name.endswith(".gtry"):
            # Keep even unused controls. GSCN adds a zero edit count before them.
            body = b"GSCN" + scene[4:24] + bytes(4) + scene[24:-4]
            scene = body + zlib.crc32(body).to_bytes(4, "little")
        require(cli("--replay-observations", capture) == scene, f"Wrong recovered scene: {capture}")
        trace = cli("--trace", name, "0", str(end))
        rows = csv.DictReader(io.StringIO(trace.decode("ascii")), delimiter="\t")
        require([r["boundary"] for r in rows] == [str(i) for i in range(end + 1)],
                f"Incomplete trace: {name}")
        require(cli("--trace-observations", capture, "0", str(end)) == trace,
                f"Wrong recorded trace: {capture}")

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

    def explain(left, right, summary, details):
        require(cli("--explain", left, right) == summary + details,
                f"Unexpected explanation: {left}, {right}")

    def compare(left, right, end, before, changed=False):
        capture = Path(left).stem + ".gobs"
        report = cli("--compare", left, right)
        historical = cli("--compare-observations", capture, right)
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
        if left == right == "fall.gtry":
            explain(left, right, expected.encode(),
                    b"Shared inputs=91, unused controls on left=1195, right=1195.\nControls matched.\n")

    for failed, retry, end in (("fall.gtry", "win.gtry", 91), ("held.gscn", "delivered.gscn", 92)):
        for name, boundary in ((failed, end), (retry, 1286)):
            check_capture(name, boundary)
            outcome = "grace=3 fell" if name == failed else "grace=4 powered the exit"
            mask = 0 if name == failed else 31
            final = f"Final: {outcome} at boundary {boundary}, cell mask={mask}, controls=1286"
            require(final.encode() in cli("--inspect", name, str(boundary)).splitlines(),
                    f"Wrong outcome: {name}")
            compare(name, name, boundary, 3 if name == failed else 4)
        compare(failed, retry, end, 3, changed=True)

    controls = originals["to-deck2.bin"]
    require(controls == bytes([1] * 4 + [17] + [1] * 13), "Wrong controls: to-deck2.bin")
    require(originals["forward.bin"] == b"\x01" * 18, "Wrong controls: forward.bin")
    regenerate("catch.gscn", "--edit", "fall.gtry", "32", "shift-cm", "2", "-150", "-50", "0")
    regenerate("touchdown.gscn", "--drive", "catch.gscn", "32", "to-deck2.bin")
    regenerate("no-jump.gscn", "--drive", "catch.gscn", "32", "forward.bin")
    fall = originals["fall.gtry"][24:-4]
    for name, inputs in (("catch.gscn", fall), ("touchdown.gscn", fall[:32] + controls),
                         ("no-jump.gscn", fall[:32] + originals["forward.bin"])):
        scene = originals[name]
        end = len(inputs)
        require(int.from_bytes(scene[16:20], "little") == end and scene[28:28 + end] == inputs,
                f"Wrong controls: {name}")
        capture = Path(name).stem + ".gobs"
        check_capture(name, end)
        require(originals[capture][16:16 + len(scene)] == scene, f"Wrong embedded scene: {capture}")
        compare(name, name, end, 3)
    shift = (
        b"Compared boundaries 0 through 91.\n"
        b"Courier differences=42, first=50, last=91.\n"
        b"Trace differences=42, first=50, last=91.\n"
        b"Colliders differences=59, first=33, last=91, first ID=2.\n"
        b"Unpaired boundaries on left=0, right=1195.\n")
    require(cli("--compare", "fall.gtry", "catch.gscn") == shift, "Unexpected deck shift")
    explain("fall.gtry", "catch.gscn", shift,
            b"Shared inputs=91, unused controls on left=1195, right=0.\nControls matched.\n"
            b"Courier first change at boundary 50, field=bounds.lo.y, left=-29340, right=-28800.\n"
            b"Trace first change at boundary 50, field=motion.bounds.lo.y, left=-29340, right=-28800.\n"
            b"Collider 2 first change at boundary 33, field=bounds.lo.x, left=194400, right=140400.\n")
    drive = (
        b"Compared boundaries 0 through 50.\nCourier matched.\nTrace matched.\nColliders matched.\n"
        b"Unpaired boundaries on left=1236, right=0.\n")
    require(cli("--compare", "catch.gscn", "touchdown.gscn") == drive, "Drive changed the first 50 steps")
    explain("catch.gscn", "touchdown.gscn", drive,
            b"Shared inputs=50, unused controls on left=0, right=0.\nControls matched.\n")
    require(b"Final: grace=3 powered the exit at boundary 1286, cell mask=31, controls=1286"
            in cli("--inspect", "catch.gscn", "1286").splitlines(), "Expected catch to reach the exit")
    touchdown = cli("--inspect", "touchdown.gscn", "50").splitlines()
    require(b"Contacts low/high x=0/0 y=2/0 z=0/0" in touchdown
            and b"Final: grace=3 playing at boundary 50, cell mask=0, controls=50" in touchdown,
            "Expected touchdown on deck 2")
    # Only input 36 and the checksum may change. The landing still matches.
    expected = bytearray(originals["touchdown.gscn"])
    expected[28 + 36] = 1
    expected[-4:] = zlib.crc32(expected[:-4]).to_bytes(4, "little")
    require(originals["no-jump.gscn"] == expected, "Wrong replacement controls")
    require(cli("--inspect", "no-jump.gscn", "50").splitlines() == touchdown, "Different landing")
    walk = (
        b"Compared boundaries 0 through 50.\n"
        b"Courier differences=3, first=37, last=39.\n"
        b"Trace differences=4, first=37, last=40.\n"
        b"Colliders matched.\nUnpaired boundaries on left=0, right=0.\n")
    require(cli("--compare", "touchdown.gscn", "no-jump.gscn") == walk,
            "Expected a temporary difference before landing")
    explain("touchdown.gscn", "no-jump.gscn", walk,
            b"Shared inputs=50, unused controls on left=0, right=0.\n"
            b"Control differences=1, first=36 (left=17, right=1), last=36.\n"
            b"Courier first change at boundary 37, field=pending, left=3, right=0.\n"
            b"Trace first change at boundary 37, field=input.jump, left=1, right=0.\n")
    (root / "invalid.bin").write_bytes(b"\x40")
    cli("--drive", "catch.gscn", "32", "invalid.bin", reject=True)
    cli("--drive", "touchdown.gscn", "51", "to-deck2.bin", reject=True)
    cli("--edit", "fall.gtry", "92", "shift-cm", "2", "-150", "-50", "0", reject=True)
    cli("--compare-observations", "catch.gobs", "touchdown.gscn", reject=True)

    exercise_deck(root, originals, cli)
    for name, end in (("original.gscn", 180), ("trial.gscn", 98)):
        check_capture(name, end)
        compare(name, name, end, 3)

    for source, moved, old, new, end, finish in (
            ("fall.gtry", "early.gtry", 36, 35, 91, 1286),
            ("held.gscn", "held-early.gscn", 36, 35, 92, 1286),
            ("trial.gscn", "landing.gscn", 0, 1, 98, 180)):
        # Check the input bytes independently of both replay and the CLI.
        # Only these two press bits and the trailing CRC may change.
        expected = bytearray(originals[source])
        start = 24 if source.endswith(".gtry") else 28
        require(expected[start + old] & 16 and not expected[start + new] & 16,
                f"Unexpected source press: {source}")
        expected[start + old] ^= 16
        expected[start + new] ^= 16
        expected[-4:] = zlib.crc32(expected[:-4]).to_bytes(4, "little")
        require(originals[moved] == expected, f"Wrong press edit: {moved}")
        regenerate(moved, "--move-jump", source, str(old), str(new))
        regenerate(source, "--move-jump", moved, str(new), str(old))
        check_capture(moved, finish)
        compare(moved, moved, finish, 3)
        first = min(old, new) + 1
        changes = f"differences={end - first + 1}, first={first}, last={end}."
        report = (f"Compared boundaries 0 through {end}.\nCourier {changes}\nTrace {changes}\n"
                  f"Colliders matched.\nUnpaired boundaries on left=0, right={finish - end}.\n")
        require(cli("--compare", source, moved) == report.encode(), f"Unexpected timing report: {moved}")
        for command in ("--compare-observations", "--explain-observations"):
            cli(command, Path(source).stem + ".gobs", moved, reject=True)

    for name in ("early.gtry", "held-early.gscn"):
        launch = cli("--inspect", name, "36").splitlines()
        require(b"Eligible=true jump=press start grace=1 buffer=0" in launch
                and b"Final: grace=3 powered the exit at boundary 1286, cell mask=31, controls=1286" in launch,
                f"Expected a successful early jump: {name}")
    landing = cli("--inspect", "landing.gscn", "59").splitlines()
    require(b"XYZ requested=(2700,-3300,0) resolved=(2700,-1260,0)" in landing
            and b"Contacts low/high x=0/0 y=90/0 z=0/0" in landing,
            "Expected the delayed jump to land on the raised deck")
    trace = cli("--trace", "landing.gscn", "59", "180").decode("ascii")
    rows = list(csv.DictReader(io.StringIO(trace), delimiter="\t"))
    # Support describes the start of the step. The first one on deck 90
    # follows the landing. Check the final contact too.
    require([r["boundary"] for r in rows] == [str(i) for i in range(59, 181)]
            and all(r["feet_y"] == "9000" and r["status"] == "0" and r["walked_off"] == "false"
                    and r["support"] == ("0" if i == 0 else "90") for i, r in enumerate(rows))
            and b"Contacts low/high x=0/0 y=90/0 z=0/0"
            in cli("--inspect", "landing.gscn", "180").splitlines(),
            "Expected continuous support on the raised deck")

    exercise_study(root, originals, cli)
    jump = cli("--inspect-observations", "held.gobs", "37").splitlines()
    require(b"Boundary 37 of 92, controls=1286." in jump and b"Input 36: controls=17" in jump
            and b"Trace before.grace=0" in jump and b"Trace input.jump=1" in jump
            and b"Courier pending=3" in jump and b"Collider 1 delta.y=0" in jump,
            "Unexpected recorded lift jump")
    cli("--inspect-observations", "held.gobs", "93", reject=True)
    cli("--trace-observations", "held.gobs", "0", "93", reject=True)

    # Model an old build that stopped the lift in code. The unedited recipe
    # runs to 91 now. The stored rows still describe the held lift through 92.
    fall, held = originals["fall.gobs"], originals["held.gobs"]
    recipe = fall[16:16 + int.from_bytes(fall[8:12], "little")]
    body = fall[:12] + held[12:16] + recipe + held[16 + len(originals["held.gscn"]):-4]
    (root / "previous.gobs").write_bytes(body + zlib.crc32(body).to_bytes(4, "little"))
    require(cli("--replay-observations", "previous.gobs") == recipe, "Wrong recipe after rebuild")
    require(cli("--trace-observations", "previous.gobs", "0", "92") ==
            cli("--trace", "held.gscn", "0", "92"), "Lost the recorded lift trace")
    require(cli("--inspect-observations", "previous.gobs", "37").splitlines() == jump,
            "Lost the original jump fields")

    # Truncate the final delta and refresh the CRC. Even spawn must be rejected.
    body = originals["held.gobs"][:-5]
    (root / "late.gobs").write_bytes(body + zlib.crc32(body).to_bytes(4, "little"))
    cli("--replay-observations", "late.gobs", reject=True)
    cli("--inspect-observations", "late.gobs", "0", reject=True)
    cli("--trace-observations", "late.gobs", "0", "0", reject=True)
    (root / "bad.gobs").write_bytes(originals["held.gobs"][:-1])
    for command in ("--compare-observations", "--explain-observations"):
        cli(command, "bad.gobs", "held.gscn", reject=True)
        cli(command, "held.gobs", "fall.gtry", reject=True)
    (root / "bad.gscn").write_bytes(originals["held.gscn"][:-1])
    cli("--explain", "fall.gtry", "bad.gscn", reject=True)
    cli("--move-jump", "bad.gscn", "36", "35", reject=True)
    cli("--move-jump", "held.gscn", "35", "34", reject=True)
    cli("--move-jump", "held.gscn", "36", "92", reject=True)
    cli("--move-jump", "win.gtry", "36", "130", reject=True)
    cli("--move-jump", "trial.gscn", "0", "0", reject=True)
    cli("--retry", "bad.gscn", "4", reject=True)
    cli("--retry", "held.gscn", "9", reject=True)
    for name, data in originals.items():
        require((root / name).read_bytes() == data, f"Modified input: {name}")


def exercise_deck(root, originals, cli):
    def deck(*args, reject=False):
        return cli(*args, tool="deckcli", reject=reject)

    source, trial = "original.gscn", "trial.gscn"
    require(deck("--record", "original.pack") == originals[source], "Cannot reproduce original.gscn")
    arrow = deck("--revise", source, "visual.pack")
    require(arrow == originals[source], "Arrow changed the recording")
    (root / "arrow.gscn").write_bytes(arrow)
    require(cli("--observe", "arrow.gscn") == originals["original.gobs"], "Cannot reproduce original.gobs")
    visual = deck("--explain", source, "visual.pack").splitlines()
    require(b"Compared boundaries 0 through 180." in visual
            and b"Unpaired boundaries original=0, revision=0." in visual
            and b"Colliders matched." in visual and b"Courier matched. Trace matched." in visual
            and b"Contacts matched. Blocked motion matched." in visual, "Unexpected arrow comparison")

    require(deck("--revise", "arrow.gscn", "trial.pack") == originals[trial], "Cannot reproduce trial.gscn")
    report = deck("--explain", "arrow.gscn", "trial.pack").splitlines()
    require(b"Original playing at boundary 180, floor=90. Revision fell at boundary 98, floor=0." in report
            and b"Compared boundaries 0 through 98." in report
            and b"Unpaired boundaries original=82, revision=0." in report
            and b"Collider 90 first changed at boundary 1." in report
            and b"Courier first changed at boundary 59. Trace first changed at boundary 59." in report
            and b"Contacts first changed at boundary 59. Blocked motion first changed at boundary 59." in report
            and b"Input 58 (controls=1) led to boundary 59." in report
            and b"  Collider 90 limited X movement from 2700 to 1200." in report,
            "Unexpected raised deck explanation")
    require(cli("--compare", source, trial) == (
        b"Compared boundaries 0 through 98.\n"
        b"Courier differences=40, first=59, last=98.\n"
        b"Trace differences=40, first=59, last=98.\n"
        b"Colliders differences=98, first=1, last=98, first ID=90.\n"
        b"Unpaired boundaries on left=82, right=0.\n"), "Unexpected raised deck comparison")
    impact = cli("--inspect", trial, "59").splitlines()
    require(b"Contacts low/high x=0/90 y=0/0 z=0/0" in impact
            and b"Final: grace=3 fell at boundary 98, cell mask=0, controls=180" in impact,
            "Unexpected raised deck impact")
    landing = cli("--inspect", source, "60").splitlines()
    require(b"Start support=0 delta=(0,0,0) walked_off=false" in landing
            and b"Contacts low/high x=0/0 y=90/0 z=0/0" in landing,
            "Expected a landing on deck 90 at boundary 60")
    cli("--inspect", trial, "99", reject=True)
    require(deck("--revise", trial, "original.pack") == originals[source], "Cannot restore original.gscn")

    # The third FWA1 word is the support ID. 91 is valid for a fresh jump only.
    pack = originals["trial.pack"]
    (root / "wrong.pack").write_bytes(pack[:8] + (91).to_bytes(4, "little") + pack[12:])
    require(deck("--record", "wrong.pack"), "Expected a valid standalone deck")
    (root / "short.pack").write_bytes(pack[:-1])
    deck("--record", "short.pack", reject=True)
    for command in ("--revise", "--explain"):
        for name in ("short.pack", "wrong.pack"):
            deck(command, source, name, reject=True)
    (root / "short.gscn").write_bytes(originals[source][:-1])
    deck("--revise", "short.gscn", "trial.pack", reject=True)
    deck("--revise", "held.gscn", "trial.pack", reject=True)
    cli("--retry", source, "9", reject=True)


def exercise_study(root, originals, cli):
    def deck(*args, reject=False):
        return cli(*args, tool="deckcli", reject=reject)

    edge = originals["edge.fjmp"]
    require(deck("--study", "59", "original.pack", "trial.pack", "--later") == edge,
            "Cannot reproduce edge.fjmp")
    require(deck("--inspect-study", "edge.fjmp") == (
        b"FJMP 1, mode=timing, boundary=59, undo=59, flags=0.\n"
        b"original end=180, outcome=playing.\n"
        b"revision end=98, outcome=fell.\n"
        b"later end=180, outcome=playing.\n"), "Unexpected edge.fjmp report")
    for role, pack, run in (("original", "original", "original"),
                            ("revision", "trial", "trial"),
                            ("later", "trial", "landing")):
        for kind in ("pack", "gscn", "gobs"):
            name = (pack if kind == "pack" else run) + "." + kind
            require(deck("--extract", "edge.fjmp", role, kind) == originals[name],
                    f"Wrong {role} extraction: {name}")

    # Damage the last block and refresh the study CRC. Even the first pack must be rejected.
    body = bytearray(edge[:-4])
    body[-1] ^= 1
    (root / "bad.fjmp").write_bytes(body + zlib.crc32(body).to_bytes(4, "little"))
    deck("--inspect-study", "bad.fjmp", reject=True)
    deck("--extract", "bad.fjmp", "original", "pack", reject=True)

    # Both saved runs fall at 98. Only the delayed jump reaches 180.
    args = ("--study", "180", "trial.pack", "trial.pack", "--later")
    (root / "tail.fjmp").write_bytes(deck(*args, "98"))
    require(deck("--inspect-study", "tail.fjmp").startswith(
        b"FJMP 1, mode=timing, boundary=180, undo=98, flags=0.\n"),
        "Unexpected undo boundary in tail.fjmp")
    deck(*args, "99", reject=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    output = parser.parse_args().output_dir
    # check_binary reads the same English binutils labels as the builder.
    os.environ["LC_ALL"] = "C"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        originals = unpack(output, root)
        exercise(root, originals)
    print(f"Verified {ARCHIVE}")
