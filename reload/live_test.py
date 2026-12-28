"""Exercise source edits in one paused Blood process. Only edit a private copy."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def until_prompt(host):
    lines = []
    for line in host.stdout:
        if line.startswith("Press Enter to rebuild"):
            return "".join(lines)
        lines.append(line)
    raise AssertionError("Host stopped before the prompt\n" + "".join(lines))


def play(root, mode):
    rule = root / "reload/sprint/rule.blood"
    supplied = rule.read_text()
    cruise = (root / "reload/cruise/rule.blood").read_text().replace("namespace cruise", "namespace sprint")
    # Invalid code at launch must not prevent the original host from starting.
    rule.write_text("namespace sprint\nfn missing(")
    with subprocess.Popen(["timeout", "-k", "5s", "180s", "./reload/run.sh", mode, "--live"],
                          cwd=root, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as host:
        def attempt(source, expected):
            if source is None:
                rule.unlink()
            else:
                rule.write_text(source)
            host.stdin.write("\n")
            host.stdin.flush()
            log = until_prompt(host)
            assert expected in log and log.endswith("Original intact through boundary 9.\n"), log
            if expected == "Build failed":
                assert " | sprint (" not in log and "Trial rejected" not in log, log
            elif "at tick" in expected:
                assert " | sprint (" not in log, log
            print(expected)

        try:
            assert "Cruise paused at boundary 9" in until_prompt(host)
            attempt(supplied, "First difference at boundary 3 (Field.PositionX)")
            attempt("namespace sprint\nfn broken(", "Build failed")
            attempt(" " * 65537, "Build failed")
            attempt(None, "Build failed")
            attempt(cruise.replace("    1\n", "    s.direction = 0\n    1\n"), "Invalid proposal at tick 2")
            # The cruise trial ends at speed zero. Reject the first call after
            # swapping it into the live flight. The original must still resume.
            attempt(cruise.replace("    s.speed =", "    if s.speed == 0 { return 0 }\n    s.speed ="),
                    "Trial declined at tick 9")
            attempt(cruise, "Matched boundaries 0 through 9")
            attempt(supplied, "First difference at boundary 3 (Field.PositionX)")
            host.stdin.write("q\n")
            host.stdin.flush()
            assert "Original cruise resumed at (19, 10)" in host.stdout.read()
            assert host.wait() == 0
        finally:
            host.stdin.close()


if __name__ == "__main__":
    original = Path(__file__).resolve().parent.parent
    with TemporaryDirectory(prefix="flight test ") as folder:
        root = Path(folder)
        for package in ["engine", "reload"]:
            shutil.copytree(original / package, root / package,
                            ignore=shutil.ignore_patterns(".blood", "__pycache__"))
        play(root, sys.argv[1] if len(sys.argv) == 2 else "--dev")
