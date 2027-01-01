"""Follow one failure from a player's computer to its source line.

Usage: check.py [OUT]

It builds the game twice with the same sources, once again with the fault
fixed, and plays them where nothing but the program exists. OUT keeps the
report, the symbols and the replies for a guide.
"""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ["engine", "minimal/game", "blackbox", "blackbox/host", "blackbox/chimes", "blackbox/tool"]
BROKEN, FIXED = "[u32; 2] = [523, 659]", "[u32; 3] = [523, 659, 784]"


def blood(where, *args):
    subprocess.run(["blood", *args], cwd=where, env={**os.environ, "BLOOD_OFFLINE": "1"}, check=True, stdout=subprocess.DEVNULL)


def sources(where):
    """A tree with only what the game needs."""
    where.mkdir()
    members = ", ".join(f'"{name}"' for name in PACKAGES)
    (where / "workspace.blood").write_text(f'Workspace {{\n    toolchain: "0.0.25"\n    members: [{members}]\n}}\n')
    for name in PACKAGES:
        (where / name).mkdir(parents=True, exist_ok=True)
        for file in (ROOT / name).glob("*.blood"):
            if not file.name.endswith("_tests.blood"):
                shutil.copy(file, where / name)
    return where


def program(where, out):
    blood(where, "build", "chimes.main", "--release", "--symbols", "-o", str(out))
    return out


class Clean:
    """A place with the programs, the system's own libraries and nothing else.

    There is no compiler, no source and no network. Where the system does not
    let us make such a place, an empty directory and environment stand in.
    """

    def __init__(self, where, programs):
        self.root = where
        for name in ["home", "proc", "tmp", "dev"]:
            (where / name).mkdir(parents=True)
        (where / "dev/null").touch()
        for path in programs:
            shutil.copy(path, where / "home" / path.name)
            subprocess.run(["strip", where / "home" / path.name], check=True) if path.name.startswith("chimes") else None
            for line in subprocess.run(["ldd", path], capture_output=True, text=True, check=True).stdout.splitlines():
                library = next((word for word in line.split() if word.startswith("/")), None)
                if library:
                    (where / library[1:]).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(library, where / library[1:])
        self.alone = subprocess.run([*self.enter(), "/home/blackbox"], capture_output=True).returncode == 2

    def enter(self):
        # A new user, network, process and file namespace. /proc shows only them.
        return ["unshare", "--user", "--map-root-user", "--net", "--pid", "--fork", "--kill-child", "--mount-proc=" + str(self.root / "proc"), "chroot", str(self.root)]

    def run(self, name, *args, code=0):
        command = [*self.enter(), f"/home/{name}"] if self.alone else [str(self.root / "home" / name)]
        cwd = self.root if self.alone else self.root / "home"
        args = [a if self.alone else a.replace("/home/", str(self.root / "home") + "/") for a in args]
        done = subprocess.run([*command, *args], cwd=cwd, env={"TMPDIR": "/tmp"} if self.alone else {}, capture_output=True, text=True, timeout=120)
        assert done.returncode == code, (name, args, done.returncode, done.stdout, done.stderr)
        return done.stdout


def has(text, *parts):
    for part in parts:
        assert part in text, (part, text)


def failure(clean, tools, out):
    """Play, look, export, and find the source on another computer."""
    said = clean.run("chimes", "play", "/home/reports", code=1)
    has(said, "bounds_check in chimes.pitch at blackbox/chimes/chimes.blood:", "Tick 123 started and did not finish.", "It held Right.", "It led to boundary 123.", "x 270, y 48, lanterns 3, pitch 659")
    shown = clean.run("chimes", "show", "/home/reports/report-0001.json")
    has(shown, "Left out: log.", "An export would hold these")
    clean.run("chimes", "export", "/home/reports/report-0001.json", "/home/report.json")
    # An export is what the preview showed, and never replaces a file.
    exported = (clean.root / "home/report.json").read_text()
    assert shown.splitlines()[-1] == exported
    clean.run("chimes", "export", "/home/reports/report-0001.json", "/home/report.json", code=2)
    assert (clean.root / "home/report.json").read_text() == exported
    clean.run("chimes", "export", "/home/reports/report-0001.json", "/home/bare.json", "--without", "inputs,values,stack,detail")
    bare = json.loads((clean.root / "home/bare.json").read_text())
    assert not (bare["inputs"] or bare["digests"] or bare["rows"] or bare["stack"] or bare["save"] or bare["log"]), bare
    report = json.loads(exported)
    # The player's program has no symbols, so its stack has only places.
    assert report["open"] == 123 and report["complete"] == 122 and len(report["inputs"]) == 124 and not any(f["name"] for f in report["stack"]), report
    # A copy of the same build repeats it from the file alone.
    has(clean.run("chimes", "replay", "/home/report.json"), "123 ticks had the same state.", "The same failure: bounds_check in chimes.pitch", "in tick 123")
    clean.run("chimes", "replay", "/home/bare.json", code=2)
    clean.run("chimes", "inputs", "/home/report.json", "/home/inputs.json")
    assert json.loads((clean.root / "home/inputs.json").read_text())["inputs"] == report["inputs"]

    home = clean.root / "home"
    shutil.copy(tools / "chimes.symbols", home)
    shutil.copytree(tools / "same", home / "same")
    told = clean.run("blackbox", "explain", "/home/report.json", "/home/chimes.symbols", "/home/same")
    has(told, "The symbols are of the same build.", "#0 chimes.pitch at blackbox/chimes/chimes.blood:", "{ PITCHES[lantern] }", "Tick 123: Lantern 3 lit, decided by chimes.Chimes.step at blackbox/chimes/chimes.blood:")
    # Without the sources, the place is known and the text is not.
    (home / "nothing").mkdir()
    gone = clean.run("blackbox", "explain", "/home/report.json", "/home/chimes.symbols", "/home/nothing")
    has(gone, "#0 chimes.pitch at blackbox/chimes/chimes.blood:", "has no blackbox/chimes/chimes.blood.")
    assert "PITCHES[" not in gone
    # With newer sources, their text would mislead.
    shutil.copytree(tools / "fixed", home / "fixed")
    moved = clean.run("blackbox", "explain", "/home/report.json", "/home/chimes.symbols", "/home/fixed")
    has(moved, "differs from the one in this build, so its lines are not shown.")
    assert "PITCHES[" not in moved
    if out:
        for name in ["report.json", "chimes.symbols"]:
            shutil.copy(home / name, out)
        (out / "play.txt").write_text(said)
        (out / "explain.txt").write_text(told)


def mismatch(clean, tools):
    """Another build, with its own symbols and its own result."""
    shutil.copy(tools / "fixed.symbols", clean.root / "home")
    other = clean.run("blackbox", "explain", "/home/report.json", "/home/fixed.symbols", "/home/fixed", code=1)
    has(other, "They say nothing about this report, and no address was looked up.")
    assert "Stack" not in other and "#0" not in other and "decided by" not in other
    ran = clean.run("chimes-fixed", "replay", "/home/report.json")
    has(ran, "This program is another build.", "123 ticks had the same state.", "No failure.")
    # A report that is cut or of a strange build tells so.
    text = (clean.root / "home/report.json").read_text()
    (clean.root / "home/unnamed.json").write_text(json.dumps({**json.loads(text), "build": None}))
    unnamed = clean.run("blackbox", "explain", "/home/unnamed.json", "/home/chimes.symbols", "/home/same", code=1)
    has(unnamed, "The report names no build, so nobody can say which symbols fit.")
    assert "#0" not in unnamed
    (clean.root / "home/cut.json").write_text(text[:-20])
    clean.run("blackbox", "explain", "/home/cut.json", "/home/chimes.symbols", code=2)
    (clean.root / "home/cut.symbols").write_text((clean.root / "home/chimes.symbols").read_text()[:-20])
    clean.run("blackbox", "explain", "/home/report.json", "/home/cut.symbols", code=2)


def start(chimes, where):
    """Play in its own group, and wait until a tick is in the journal."""
    recorder = subprocess.Popen([chimes, "play", where], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(500):
        children = Path(f"/proc/{recorder.pid}/task/{recorder.pid}/children").read_text().split()
        if children and (where / "run.fwbox").exists() and (where / "run.fwbox").stat().st_size > 100000:
            time.sleep(0.5)
            return recorder, int(children[0])
        time.sleep(0.01)
    raise AssertionError("The game did not start")


def interruption(chimes, where):
    """Stop the game, the recorder or both in the middle of a flight."""
    def command(*args, code=0):
        done = subprocess.run([chimes, *args], capture_output=True, text=True, timeout=120)
        assert done.returncode == code, (args, done.returncode, done.stdout, done.stderr)
        return done.stdout + done.stderr

    # Somebody kills the game. The recorder sees the signal and no reason.
    recorder, game = start(chimes, where)
    os.kill(game, signal.SIGKILL)
    assert recorder.wait(20) == 1
    said = command("show", where / "report-0001.json")
    has(said, "Signal 9 ended the program, without a message from Blood.", "is the last complete one.")
    assert json.loads((where / "report-0001.json").read_text())["failure"] is None

    # The recorder dies first, and the game still runs.
    recorder, game = start(chimes, where)
    os.kill(recorder.pid, signal.SIGKILL)
    recorder.wait(20)
    has(command("recover", where, code=2), "The game still runs")
    has(command("play", where, code=2), "The game still runs")
    os.kill(game, signal.SIGKILL)
    for _ in range(500):
        if not Path(f"/proc/{game}").exists() or Path(f"/proc/{game}/stat").read_text().split()[2] == "Z":
            break
        time.sleep(0.01)
    said = command("recover", where)
    has(said, "Nobody saw how this run ended. The recorder stopped first.", "is the last complete one.")
    assert "The program stopped with" not in said
    has(command("recover", where), "No run was cut off")
    # Its inputs still play, and nobody claims to have found the failure.
    has(command("replay", where / "report-0002.json", code=1), "The report holds no failure to compare with.")

    # The computer stops in the middle of a write. What is left is shorter.
    recorder, game = start(chimes, where)
    os.killpg(recorder.pid, signal.SIGKILL)
    recorder.wait(20)
    time.sleep(0.2)
    journal = where / "run.fwbox"
    whole = journal.read_bytes()
    journal.write_bytes(whole[:len(whole) // 2])
    said = command("play", where, code=1)
    has(said, "An earlier run was cut off.")
    cut = json.loads((where / "report-0003.json").read_text())
    assert cut["complete"] is None and cut["inputs"] == [] and cut["ending"]["kind"] == "unseen", cut

    # The directory keeps eight reports.
    for _ in range(6):
        recorder, game = start(chimes, where)
        os.kill(game, signal.SIGKILL)
        recorder.wait(20)
    names = sorted(p.name for p in where.glob("report-*.json"))
    assert names == [f"report-{n:04}.json" for n in range(3, 11)], names
    assert sorted(p.name for p in where.iterdir() if p.name not in names) == ["run.lock"]
    assert all(p.stat().st_mode & 0o77 == 0 for p in [where, *where.iterdir()])


def main():
    out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        tools = Path(temporary) / "tools"
        tools.mkdir()
        same, fixed = sources(tools / "same"), sources(tools / "fixed")
        code = fixed / "blackbox/chimes/chimes.blood"
        text = code.read_text()
        assert text.count(BROKEN) == 1
        code.write_text("// A newer version.\n" + text.replace(BROKEN, FIXED))
        chimes, other = program(same, tools / "chimes"), program(fixed, tools / "chimes-fixed")
        blood(same, "build", "boxtool.main", "--release", "-o", str(tools / "blackbox"))
        for name, where in [("chimes", same), ("fixed", fixed)]:
            subprocess.run([tools / "blackbox", "keep", chimes if name == "chimes" else other, where, tools / f"{name}.symbols"], check=True, stdout=subprocess.DEVNULL)
        # The symbols name no directory of this computer.
        assert str(tools) not in (tools / "chimes.symbols").read_text()
        for name in PACKAGES:
            shutil.rmtree(same / name / "target", ignore_errors=True)
        clean = Clean(Path(temporary) / "clean", [chimes, other, tools / "blackbox"])
        failure(clean, tools, out)
        mismatch(clean, tools)
        # The fixed game ends well and leaves no report.
        clean.run("chimes-fixed", "play", "/home/well")
        assert [p.name for p in (clean.root / "home/well").iterdir()] == ["run.lock"]
        interruption(clean.root / "home/chimes", Path(temporary) / "cut")
        place = "a place with only the programs and the system's libraries" if clean.alone else "an empty directory, because this system allows no separate place"
        print(f"The report led to its source in {place}.")


main()
