"""Follow one failure from a player's computer to its source line.

Usage: check.py [OUT]

It builds the game twice with the same sources, once again with the fault
fixed, and plays them where nothing but the program exists. OUT keeps the
report, the symbols and the replies for a guide.
"""

import fcntl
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
        # A refusal is on the standard error.
        return done.stderr if code == 2 else done.stdout


def has(text, *parts):
    for part in parts:
        assert part in text, (part, text)


def failure(clean, tools, out):
    """Play, look, export, and find the source on another computer."""
    said = clean.run("chimes", "play", "/home/reports", code=1)
    has(said, "bounds_check in chimes.pitch at blackbox/chimes/chimes.blood:", "Tick 123 started, and nothing says that it finished.", "It held Right.", "It led to boundary 123.", "x 270, y 48, lanterns 3, pitch 659")
    shown = clean.run("chimes", "show", "/home/reports/report-0001.json")
    has(shown, "Left out: log.", "An export would hold these")
    clean.run("chimes", "show", "/home/reports/report-0001.json", "--with", "log", "--without", "values", code=2)
    clean.run("chimes", "export", "/home/reports/report-0001.json", "/home/report.json")
    # An export is what the preview showed, and never replaces a file.
    exported = (clean.root / "home/report.json").read_text()
    assert shown.splitlines()[-1] == exported
    clean.run("chimes", "export", "/home/reports/report-0001.json", "/home/report.json", code=2)
    assert (clean.root / "home/report.json").read_text() == exported
    clean.run("chimes", "export", "/home/reports/report-0001.json", "/home/bare.json", "--without", "inputs,values,stack,detail")
    bare = json.loads((clean.root / "home/bare.json").read_text())
    assert not (bare["inputs"] or bare["digests"] or bare["rows"] or bare["stack"] or bare["save"] or bare["log"]), bare
    clean.run("chimes", "export", "/home/reports/report-0001.json", "/home/blind.json", "--without", "values")
    blind = json.loads((clean.root / "home/blind.json").read_text())
    assert blind["inputs"] and not (blind["rows"] or blind["save"] or any(blind["digests"])), blind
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
    has(told, "The symbols are of the same build.", "#0 chimes.pitch at blackbox/chimes/chimes.blood:", "{ PITCHES[lantern] }", "     in chimes.Chimes.ring at blackbox/chimes/chimes.blood:", "{ c.pitch = pitch(i) }", "#1 chimes.play at blackbox/chimes/main.blood:", "c.ring(lit)", "break blackbox/chimes/chimes.blood:", "Tick 123: Lantern 3 lit, decided by chimes.Chimes.step at blackbox/chimes/chimes.blood:")
    # Without the sources, the place is known and the text is not.
    (home / "nothing").mkdir()
    gone = clean.run("blackbox", "explain", "/home/report.json", "/home/chimes.symbols", "/home/nothing")
    has(gone, "#0 chimes.pitch at blackbox/chimes/chimes.blood:", "has no blackbox/chimes/chimes.blood.")
    assert "PITCHES[" not in gone
    # With newer sources, their text would mislead.
    shutil.copytree(tools / "fixed", home / "fixed")
    moved = clean.run("blackbox", "explain", "/home/report.json", "/home/chimes.symbols", "/home/fixed")
    has(moved, "differs from the one that was kept with this build, so its lines are not shown.")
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
    # A report can come from anybody. None of its words end up in a command.
    hostile = json.loads(text)
    hostile["failure"]["file"] = "a.blood:1' -ex 'shell touch /home/harm' '"
    (clean.root / "home/hostile.json").write_text(json.dumps(hostile))
    told = clean.run("blackbox", "explain", "/home/hostile.json", "/home/chimes.symbols", "/home/same")
    assert "gdb" not in told and "#0 chimes.pitch" in told, told
    # Neither way to start takes a report of another game or other saves, and a
    # strange name does nothing to the terminal.
    for field, value in [("schema", 2), ("game", "\x1b[2Jother")]:
        (clean.root / "home/other.json").write_text(json.dumps({**json.loads(text), field: value}))
        for way in ["replay", "debug"]:
            no = clean.run("chimes", way, "/home/other.json", code=2)
            has(no, "This is Chimes with version 1.")
            assert "\x1b" not in no, no
    # An export that nobody could read is not written.
    wide = json.dumps({**json.loads(text), "release": "\u200b" * 45000}, ensure_ascii=False)
    (clean.root / "home/wide.json").write_text(wide)
    for way in [["show", "/home/wide.json"], ["export", "/home/wide.json", "/home/wide-out.json"]]:
        has(clean.run("chimes", *way, code=2), "A report has at most 262144.")
    assert not (clean.root / "home/wide-out.json").exists()
    # A report without some of its inputs plays well up to there, and that
    # proves nothing.
    partial = json.loads(text)
    partial["inputs"][50] = None
    # A tick without its input has no state either.
    (clean.root / "home/partial.json").write_text(json.dumps(partial))
    clean.run("chimes", "replay", "/home/partial.json", code=2)
    partial["digests"][50] = None
    (clean.root / "home/partial.json").write_text(json.dumps(partial))
    has(clean.run("chimes", "replay", "/home/partial.json", code=1), "50 ticks had the same state.", "that says nothing about bounds_check", "lost the input of tick 50, so the replay did not reach tick 123.")
    (clean.root / "home/cut.json").write_text(text[:-20])
    clean.run("blackbox", "explain", "/home/cut.json", "/home/chimes.symbols", code=2)
    (clean.root / "home/cut.symbols").write_text((clean.root / "home/chimes.symbols").read_text()[:-20])
    clean.run("blackbox", "explain", "/home/report.json", "/home/cut.symbols", code=2)


def journals(where):
    return [p for p in where.glob("run-*/journal") if p.exists()]


def start(chimes, where):
    """Play in its own group, and wait until a tick is in the journal."""
    recorder = subprocess.Popen([chimes, "play", where], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(500):
        children = Path(f"/proc/{recorder.pid}/task/{recorder.pid}/children").read_text().split()
        if children and journals(where):
            time.sleep(0.5)
            return recorder, int(children[0])
        time.sleep(0.01)
    raise AssertionError("The game did not start")


def gone(process):
    for _ in range(500):
        if not Path(f"/proc/{process}").exists() or Path(f"/proc/{process}/stat").read_text().split()[2] == "Z":
            return
        time.sleep(0.01)
    raise AssertionError("The game did not end")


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
    has(said, "Signal 9 ended the program, without a message from Blood.", "is the last one with a whole record.")
    assert json.loads((where / "report-0001.json").read_text())["failure"] is None

    # The recorder dies first, and the game still runs.
    recorder, game = start(chimes, where)
    os.kill(recorder.pid, signal.SIGKILL)
    recorder.wait(20)
    has(command("recover", where, code=2), "The game still runs")
    has(command("play", where, code=2), "The game still runs")
    os.kill(game, signal.SIGKILL)
    gone(game)
    said = command("recover", where)
    has(said, "Nobody saw how this run ended. The recorder stopped first.", "is the last one with a whole record.")
    assert "The program stopped with" not in said
    has(command("recover", where), "No run was cut off")
    # Its inputs still play, and nobody claims to have found the failure.
    has(command("replay", where / "report-0002.json", code=1), "The report holds no failure to compare with.")

    # The same, but its log ends like a trap. It says so and claims nothing.
    recorder, game = start(chimes, where)
    os.killpg(recorder.pid, signal.SIGKILL)
    recorder.wait(20)
    gone(game)
    with (journals(where)[0].parent / "log").open("a") as log:
        log.write("blood trap: bounds_check in chimes:chimes.pitch at blackbox/chimes/chimes.blood:15: index 2 out of bounds for len 2\n")
    said = command("recover", where)
    has(said, "Nothing confirms it, but its log has bounds_check")
    has(command("replay", where / "report-0003.json", code=1), "Nothing confirms the failure in the report")

    # The computer stops in the middle of a write. What is left is shorter.
    recorder, game = start(chimes, where)
    os.killpg(recorder.pid, signal.SIGKILL)
    recorder.wait(20)
    time.sleep(0.2)
    journal = journals(where)[0]
    whole = journal.read_bytes()
    journal.write_bytes(whole[:len(whole) // 2])
    said = command("play", where, code=1)
    has(said, "An earlier run was cut off.")
    cut = json.loads((where / "report-0004.json").read_text())
    assert cut["complete"] is None and cut["inputs"] == [] and cut["ending"]["kind"] == "unseen", cut

    # The directory keeps eight reports.
    for _ in range(6):
        recorder, game = start(chimes, where)
        os.kill(game, signal.SIGKILL)
        recorder.wait(20)
    names = sorted(p.name for p in where.glob("report-*.json"))
    assert names == [f"report-{n:04}.json" for n in range(4, 12)], names
    assert sorted(p.name for p in where.iterdir() if p.name not in names) == ["reports.list", "run.lock"]
    assert all(p.stat().st_mode & 0o77 == 0 for p in [where, *where.iterdir()])


def strangers(chimes, where):
    """Files of somebody else in the player's directory stay as they are."""
    where.mkdir()
    (where / "run.log").write_text("mine")
    (where / "run.fwbox").mkdir()
    (where / "run.fwbox/photo").write_text("mine")
    (where / "journal").write_text("mine")
    os.mkfifo(where / "log")
    (where / "run-1-2").mkdir()
    (where / "run-1-2/log").write_text("mine")
    (where / "run-3-4").symlink_to(where / "run.fwbox")
    for name in ["run-123", "old-1-2", "run---", "run-1-2-3", "run-4-"]:
        (where / name).mkdir()
    for name, text in [("run-9-1", ""), ("run-9-2", "frame"), ("old-9", "framewake blackbox 1\n")]:
        (where / name).mkdir()
        (where / name / "made-by").write_text(text)
    (where / "report-0001.json").write_text("mine")

    def held():
        return {str(p.relative_to(where)): "fifo" if p.is_fifo() else "" if p.is_dir() else p.read_text() for p in sorted(where.rglob("*")) if p.name not in ("run.lock", "reports.list") and not p.name.startswith("report-0")}

    def run(*args, code):
        done = subprocess.run([chimes, *args], capture_output=True, text=True, timeout=60)
        assert done.returncode == code, (args, done.returncode, done.stdout, done.stderr)
        return done.stdout + done.stderr

    before = held()
    has(run("recover", where, code=0), "No run was cut off")
    for _ in range(9):
        run("play", where, code=1)
    assert held() == before, held()
    # Eight reports of ours are left, and the one that is not ours.
    assert (where / "report-0001.json").read_text() == "mine" and len(list(where.glob("report-*.json"))) == 9
    # A good report of another game, and one of ours that somebody edited, are
    # not ours to delete. A damaged list deletes nothing.
    ours = sorted(where.glob("report-*.json"))[1:]
    guest = json.loads(ours[0].read_text())
    guest["game"] = "another"
    ours[0].write_text(json.dumps(guest))
    ours[1].unlink()
    for _ in range(9):
        run("play", where, code=1)
    assert json.loads(ours[0].read_text())["game"] == "another" and not ours[1].exists() and not ours[2].exists()
    assert len(list(where.glob("report-*.json"))) == 10
    rows = (where / "reports.list").read_text()
    (where / "reports.list").write_text(rows[:-5])
    has(run("play", where, code=1), "reports.list is damaged, so no old report is deleted.")
    assert len(list(where.glob("report-*.json"))) == 11 and (where / "reports.list").read_text() == rows[:-5]
    (where / "reports.list").write_text(rows)
    run("play", where, code=1)
    (where / "reports.list").write_text(rows[:-2] + "z\n")
    has(run("play", where, code=1), "reports.list is damaged")
    (where / "reports.list").write_text(rows)
    left = len(list(where.glob("report-*.json")))
    assert left == 12, left
    # A run with a file that no run writes is not cleared away.
    odd = where / "run-5-6"
    odd.mkdir()
    for name, text in [("made-by", "framewake blackbox 1\n"), ("log", ""), ("photo", "mine")]:
        (odd / name).write_text(text)
    has(run("recover", where, code=2), "has photo, which no run wrote")
    [moved] = [p.parent for p in where.glob("old-*/photo")]
    assert moved.joinpath("photo").read_text() == "mine" and not odd.exists() and len(list(where.glob("report-*.json"))) == left
    (moved / "photo").unlink()
    has(run("recover", where, code=0), "report-")
    # Two runs can leave the very same report. A number never comes back, so a
    # new one is not taken for an old one that somebody deleted.
    for round in range(3):
        for path in where.glob("report-*.json"):
            path.unlink()
        for k in range(8):
            same = where / f"run-5-{100 + k}"
            same.mkdir()
            (same / "made-by").write_text("framewake blackbox 1\n")
            (same / "log").write_text("")
        run("recover", where, code=0)
        assert len(list(where.glob("report-*.json"))) == 8 and not list(where.glob("run-5-1*")), round
    # One more than a directory keeps. The oldest goes, and the rest are read.
    for k in range(9):
        same = where / f"run-5-{200 + k}"
        same.mkdir()
        (same / "made-by").write_text("framewake blackbox 1\n")
        (same / "log").write_text("")
    said = run("recover", where, code=0)
    has(said, "1 more run was cut off. Its report is gone, because")
    assert said.count("The report is ") == 8 and len(list(where.glob("report-*.json"))) == 8
    (where / "report-0001.json").write_text("mine")
    # Both names of a run can be somebody's empty directory. Each stays.
    for name, other in [("run-7-8", "old-7-8"), ("old-9-8", "run-9-8")]:
        for path in [where / name, where / other]:
            path.mkdir()
        number = (where / other).stat().st_ino
        (where / name / "made-by").write_text("framewake blackbox 1\n")
        (where / name / "log").write_text("")
        has(run("recover", where, code=0), "report-")
        assert not (where / name).exists() and (where / other).stat().st_ino == number and not list((where / other).iterdir())
        (where / other).rmdir()
    # A game that still runs keeps its journal, and nothing else moves.
    (where / "run-7-9").mkdir()
    (where / "run-7-9/made-by").write_text("framewake blackbox 1\n")
    with open(where / "run-7-9/journal", "w") as journal:
        fcntl.flock(journal, fcntl.LOCK_EX)
        (where / "old-7-9").mkdir()
        for _ in range(2):
            has(run("recover", where, code=2), "The game still runs")
        assert (where / "old-7-9").exists() and not list((where / "old-7-9").iterdir())
    has(run("recover", where, code=0), "report-")
    (where / "old-7-9").rmdir()
    # A lock that is a link would touch another file.
    (where / "run.lock").unlink()
    (where / "run.lock").symlink_to(where / "elsewhere")
    has(run("play", where, code=2), "is not the file of a recorder")
    assert not (where / "elsewhere").exists()


def delayed(chimes, where):
    """The recorder dies while its game is only starting."""
    def run(*args):
        return subprocess.run([chimes, *args], capture_output=True, text=True, timeout=60)

    # Before the game made its journal, and before it gave it its name.
    for early in [False, True]:
        where.mkdir(exist_ok=True)
        mine = where / "run-7-8"
        mine.mkdir()
        (mine / "made-by").write_text("framewake blackbox 1\n")
        (mine / "log").write_text("")
        if early:
            (mine / "journal.new").write_bytes(b"\0" * 1000)
        assert run("recover", where).returncode == 0 and not list(where.glob("*-7-8"))
        # The late game finds its place gone and makes no other.
        late = run("game", mine / "journal")
        assert late.returncode == 2 and not mine.exists(), late
    # At any moment of the start. What is found is of one run, from its start.
    flight = None
    for n in range(40):
        recorder = subprocess.Popen([chimes, "play", where], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(n * 0.0005)
        recorder.kill()
        recorder.wait(20)
        again = run("recover", where)
        assert again.returncode in (0, 2), again
        if again.returncode == 2:
            has(again.stderr, "The game still runs")
            os.killpg(recorder.pid, signal.SIGKILL)
            time.sleep(0.05)
            assert run("recover", where).returncode == 0
        else:
            # A game that started late ends by itself.
            time.sleep(0.05)
            try:
                os.killpg(recorder.pid, signal.SIGKILL)
                raise AssertionError("A game runs without its place")
            except ProcessLookupError:
                pass
        # A recorder that died before it marked its directory leaves that one.
        for path in [*where.glob("run-*"), *where.glob("old-*")]:
            held = {p.name: p.read_text() for p in path.iterdir()}
            assert not held or (list(held) == ["made-by"] and held["made-by"] != "framewake blackbox 1\n"), held
        for path in where.glob("report-*.json"):
            found = json.loads(path.read_text())
            assert found["from"] == 0 and found["lost"] == 0 and found["failure"] is None, found
            flight = flight or found["inputs"]
            length = min(len(flight), len(found["inputs"]))
            assert found["inputs"][:length] == flight[:length], found


def outside(tools, same, chimes):
    """A link that leads out of the sources gives no checksum."""
    linked = tools / "linked"
    shutil.copytree(same, linked, ignore=shutil.ignore_patterns("target"))
    secret = tools / "secret.blood"
    (linked / "blackbox/chimes/chimes.blood").rename(secret)
    (linked / "blackbox/chimes/chimes.blood").symlink_to(secret)
    # One that stays inside is fine.
    (linked / "blackbox/chimes/main.blood").rename(linked / "main.blood")
    (linked / "blackbox/chimes/main.blood").symlink_to(linked / "main.blood")
    old = os.umask(0)
    subprocess.run([tools / "blackbox", "keep", chimes, linked, tools / "linked.symbols"], check=True, stdout=subprocess.DEVNULL)
    os.umask(old)
    assert (tools / "linked.symbols").stat().st_mode & 0o777 == 0o600
    sums = {f["path"]: f["sum"] for f in json.loads((tools / "linked.symbols").read_text())["files"]}
    assert sums["blackbox/chimes/chimes.blood"] is None and sums["blackbox/chimes/main.blood"]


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
        # The symbols name no directory of this computer, and are its owner's.
        assert str(tools) not in (tools / "chimes.symbols").read_text()
        assert (tools / "chimes.symbols").stat().st_mode & 0o77 == 0
        outside(tools, same, chimes)
        for name in PACKAGES:
            shutil.rmtree(same / name / "target", ignore_errors=True)
        clean = Clean(Path(temporary) / "clean", [chimes, other, tools / "blackbox"])
        failure(clean, tools, out)
        mismatch(clean, tools)
        # The fixed game ends well and leaves no report.
        clean.run("chimes-fixed", "play", "/home/well")
        assert [p.name for p in (clean.root / "home/well").iterdir()] == ["run.lock"]
        (clean.root / "home/well/reports.list").write_text("no list")
        has(clean.run("chimes-fixed", "play", "/home/well"), "reports.list is damaged")
        interruption(clean.root / "home/chimes", Path(temporary) / "cut")
        strangers(clean.root / "home/chimes", Path(temporary) / "strangers")
        delayed(clean.root / "home/chimes", Path(temporary) / "delayed")
        place = "a place with only the programs and the system's libraries" if clean.alone else "an empty directory, because this system allows no separate place"
        print(f"The report led to its source in {place}.")


main()
