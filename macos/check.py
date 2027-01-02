"""Try the built app on a Mac as a player does: open it, play, leave it, resize it.

python3 macos/check.py KIT NEW_FOLDER [--retina]

It presses keys with System Events, so the terminal needs the Accessibility and Screen Recording
permissions. Do not touch the Mac meanwhile. The folder gets a report, pictures and the recording.
--retina adds a virtual display with two pixels for each point and tries the game there.
"""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

RIGHT, SPACE, ESCAPE = 124, 49, 53


def run(*command, **more):
    return subprocess.run([str(c) for c in command], capture_output=True, text=True, timeout=120, **more)


def script(text):
    done = run("osascript", "-e", text)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def events(text):
    return script(f'tell application "System Events" to {text}')


def until(what, why, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if value := what():
                return value
        except AssertionError:
            pass
        time.sleep(0.1)
    raise AssertionError(why)


class App:
    """One start of the app through Launch Services, as from the Finder."""

    def __init__(self, app, out, name, *arguments):
        self.out, self.err, self.began = out / f"{name}.out", out / f"{name}.err", time.monotonic()
        self.process = subprocess.Popen(["open", "-n", "-W", "--stdout", str(self.out), "--stderr", str(self.err), str(app),
                                         "--args", *map(str, arguments)])

    def title(self):
        return events('get name of window 1 of process "Crossing"')

    def front(self):
        script('tell application "Crossing" to activate')
        until(lambda: events('get frontmost of process "Crossing"') == "true", "The app does not come to the front")

    def end(self, seconds=40):
        self.process.wait(timeout=seconds)
        return self.out.read_text(), self.err.read_text()


def retina(app, out):
    """The game on a display with two pixels for each point."""
    tool = out / "retina"
    done = run("clang", "-fobjc-arc", "-framework", "AppKit", Path(__file__).with_name("retina.m"), "-o", tool)
    assert done.returncode == 0, done.stderr
    display = subprocess.Popen([tool], stdout=subprocess.PIPE, text=True)
    try:
        line = display.stdout.readline()
        assert line, "No virtual display"
        about = json.loads(line)
        assert about["pixels"] == [2 * v for v in about["points"]], about
        game = App(app, out, "retina", "--record")
        until(lambda: "Crossing |" in game.title(), "No window")
        game.front()
        events(f'set position of window 1 of process "Crossing" to {{{about["x"] + 100}, {about["y"] + 60}}}')
        time.sleep(1)
        number = events('get position of window 1 of process "Crossing"')
        for screen in "1", "2":
            run("screencapture", "-x", "-D", screen, out / f"retina-{screen}.png")
        events(f"key code {ESCAPE}")
        game.end()
        return {**about, "window": number}
    finally:
        display.kill()
        display.wait()


def main():
    kit, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    out.mkdir()
    # A path that a player can have.
    home = out / "My Games é"
    shutil.copytree(kit, home, symlinks=True)
    app, tools, report = home / "Crossing.app", home / "tools", {}
    picture = lambda name: run("screencapture", "-x", out / f"{name}.png")
    report["system"] = {"macos": run("sw_vers", "-productVersion").stdout.strip(), "build": run("sw_vers", "-buildVersion").stdout.strip(),
                        "chip": run("sysctl", "-n", "machdep.cpu.brand_string").stdout.strip(),
                        "display": run("system_profiler", "-json", "SPDisplaysDataType").stdout and json.loads(run("system_profiler", "-json", "SPDisplaysDataType").stdout)["SPDisplaysDataType"]}
    report["signature"] = run("codesign", "-dv", app).stderr.splitlines()
    report["gatekeeper"] = (run("spctl", "--assess", "--type", "execute", "-v", app).stderr or "").strip()

    # Without a developer's folders in the environment, and with the library from the bundle.
    text, error = App(app, out, "demo", "--demo").end()
    assert text == "Arrived at boundary 341 | audio true\n", (text, error)
    report["demo"] = text.strip()

    # Play with keys, go to the Finder and come back.
    game = App(app, out, "played", "--record")
    until(lambda: "Crossing |" in game.title(), "No window")
    game.front()
    picture("open")
    # In one script, because each start of osascript takes longer than the jump may wait.
    script(f'''tell application "System Events"
        key down {RIGHT}
        delay 0.3
        key code {SPACE}
        delay 0.3
    end tell
    tell application "Finder" to activate''')
    until(lambda: "Paused" in game.title(), "It does not pause without the focus")
    picture("paused")
    time.sleep(3)
    events(f"key up {RIGHT}")
    game.front()
    until(lambda: "Paused" not in game.title(), "It does not go on with the focus")
    # A new size. The game keeps whole pixels and gets black edges.
    sizes = {}
    for name, size in (("large", (1000, 700)), ("small", (500, 330)), ("usual", (960, 568))):
        events(f'set size of window 1 of process "Crossing" to {{{size[0]}, {size[1]}}}')
        time.sleep(0.5)
        sizes[name] = events('get size of window 1 of process "Crossing"')
        picture(name)
    report["sizes"] = sizes
    events("key code 35")
    until(lambda: "Paused" in game.title(), "P does not pause")
    events("key code 35")
    until(lambda: "Paused" not in game.title(), "P does not go on")
    time.sleep(0.5)
    events(f"key code {ESCAPE}")
    text, error = game.end()
    (out / "played.json").write_text(text)
    wall = time.monotonic() - game.began
    inputs = json.loads(text)["inputs"]
    report["played"] = {"ticks": len(inputs), "seconds": round(wall, 1), "right": sum(bool(i & 2) for i in inputs), "jumps": sum(bool(i & 4) for i in inputs)}
    assert report["played"]["right"] > 20 and report["played"]["jumps"] == 1, report["played"]
    assert len(inputs) / 60 < wall - 3, "The time in the Finder counted"
    text, error = App(app, out, "replayed", "--replay", out / "played.json").end()
    report["replayed"] = text.strip()

    if "--retina" in sys.argv:
        report["retina"] = retina(app, out)

    # A Mac that is too busy for the game. It makes up for the time afterwards and loses no tick.
    game = App(app, out, "halted", "--record")
    until(lambda: "Crossing |" in game.title(), "No window")
    game.front()
    began, process = time.monotonic(), int(events('get unix id of process "Crossing"'))
    os.kill(process, signal.SIGSTOP)
    time.sleep(3)
    os.kill(process, signal.SIGCONT)
    time.sleep(3)
    events(f"key code {ESCAPE}")
    wall = time.monotonic() - began
    text, error = game.end()
    report["halted"] = {"ticks": len(json.loads(text)["inputs"]), "seconds": round(wall, 2)}
    assert report["halted"]["ticks"] / 60 > wall - 0.5, report["halted"]

    # The pad of SDL: put in, pressed and pulled out.
    done = run(tools / "beacon-bay", "--smoke")
    assert done.returncode == 0, done
    report["pad"] = done.stdout.strip()

    # Frames of the usual player.
    flight = out / "climb.json"
    flight.write_text(run(tools / "firefly-headless", "--demo").stdout)
    for mode in ("--benchmark", "--benchmark-normal"):
        done = run(tools / "firefly", mode, flight, "--device")
        (out / f"frames{mode[11:] or '-paced'}.txt").write_text(done.stdout + done.stderr)
        report["frames" + (mode[11:] or "-paced")] = done.returncode
    shutil.rmtree(home)
    (out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
