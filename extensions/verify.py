"""Change the gameplay package in a copy, and see what old recordings say to it. Offline.

Usage: verify.py DIRECTORY, which gets the recordings of both games
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GAMES = {"mote": 124, "crossing": 341}
CLI, WEB, PACKAGE = "extensions/games/cli", "extensions/games/web", "extensions/streaks"
OFFLINE = dict(os.environ, BLOOD_OFFLINE="1")


def run(*args, data=None, refused=None, cwd=None):
    done = subprocess.run([str(a) for a in args], input=data, capture_output=True, timeout=600, cwd=cwd, env=OFFLINE)
    if refused is None:
        assert done.returncode == 0, (args, done.stderr.decode()[-2000:])
    else:
        # A refusal says why, and gives nothing that somebody could take for a result.
        assert done.returncode == 1 and not done.stdout and refused in done.stderr.decode(), (args, refused, done)
    return done.stdout


def edit(path, old, new):
    text = path.read_text()
    assert text.count(old) == 1, (path, old, text.count(old))
    path.write_text(text.replace(old, new))


def build(tree, name):
    out = tree / name
    run("blood", "build", CLI, "--release", "-o", out, cwd=tree)
    return out


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as place:
        place = Path(place)
        extend = place / "extend"
        run("blood", "build", "extensions/tool", "--release", "-o", extend, cwd=ROOT)
        run(extend, "check", ROOT)

        # What an export needs, and then a project that has nothing else. No editor is in it.
        exports = [json.loads(run(extend, "export", ROOT, entry, target)) for entry, target in ((CLI, "linux-x86_64"), (WEB, "web"))]
        editor = json.loads((ROOT / "extensions.json").read_text())["editor"]
        folders = sorted({f for e in exports for f in e["packages"]})
        assert editor and not any(f == e or f.startswith(e + "/") for f in folders for e in editor), folders
        assert all(e["extensions"] == ["streaks"] for e in exports)
        first = place / "first"
        for folder in folders:
            shutil.copytree(ROOT / folder, first / folder, ignore=lambda d, names: [n for n in names if (Path(d) / n).is_dir()], dirs_exist_ok=True)
        (first / "workspace.blood").write_text("Workspace {\n    toolchain: \"0.0.25\"\n    members: [" + ", ".join(f'"{f}"' for f in folders) + "]\n}\n")
        (first / "extensions.json").write_text(json.dumps(dict(format=1, extensions=[PACKAGE], editor=[])))
        shutil.copy(ROOT / "extensions.lock.json", first)
        run(extend, "check", first)
        one = build(first, "one")
        run("blood", "build", "stretchweb", "--target", "wasm32-unknown-unknown", "--emit", "cdylib", "--release", "-o", first / "web.wasm", cwd=first)
        whole = place / "whole"
        run("blood", "build", CLI, "--release", "-o", whole, cwd=ROOT)
        old, traces, bare = {}, {}, {}
        for game, end in GAMES.items():
            old[game] = run(one, game, "record")
            assert old[game] == run(whole, game, "record")
            (out / f"{game}.fwrn").write_bytes(old[game])
            traces[game] = run(one, game, "trace", data=old[game])
            bare[game] = run(one, game, "bare", data=old[game])
            assert len(traces[game].splitlines()) == end + 1
        print(f"Native and web exports build from {len(folders)} packages, without the {len(editor)} editor folders.")

        def about(exe, tree):
            """The program and the manifest say the same about the package."""
            said, manifest = json.loads(run(exe, "about")), json.loads((tree / PACKAGE / "extension.json").read_text())
            assert said == {k: manifest[k] for k in said} and len(said) == 5, (said, manifest)

        about(one, first)

        # A newer build with the same rules, written in another way.
        second = place / "second"
        shutil.copytree(first, second)
        edit(second / PACKAGE / "streaks.blood", "s.waiting = s.waiting[1..].to_vec()", "let kept: Vec<Timeout> = []\n        for i in 1u64..s.waiting.len() { kept.push(s.waiting[i]) }\n        s.waiting = kept")
        edit(second / PACKAGE / "streaks.blood", "build: 1, schema: 1, content: 1", "build: 2, schema: 1, content: 1")
        run(extend, "check", second, refused="streaks.blood is not as it was pinned")
        edit(second / PACKAGE / "extension.json", '"version": "1.0.0"', '"version": "1.0.1"')
        edit(second / PACKAGE / "extension.json", '"build": 1', '"build": 2')
        assert b"streaks 1.0.1" in run(extend, "pin", second)
        two = build(second, "two")
        about(two, second)
        boundaries = 0
        for game, end in GAMES.items():
            assert run(two, game, "trace", data=old[game]) == traces[game]
            lines = traces[game].splitlines()
            for at in range(end + 1):
                # Each boundary by itself, from the save before it.
                assert run(two, game, "seek", at, data=old[game]).strip() == lines[at]
                boundaries += 1
            new = run(two, game, "record")
            assert new != old[game]
            strip = lambda text: re.sub(rb'"build":\d+', b"", text)
            assert strip(run(one, game, "trace", data=new)) == strip(traces[game])
            # A trial of the new build starts from the old run.
            trial = run(two, game, "fork", end // 2, 2, "0,0,0", data=old[game])
            builds = [json.loads(line) for line in run(two, game, "trace", data=trial).splitlines()]
            assert [b["build"] for b in builds] == [1001] * (end // 2 + 1) + [1002] * (len(builds) - end // 2 - 1)
        print(f"A newer build with the same rules gave the same at all {boundaries} boundaries, in both directions.")

        # Other rules. One says so, and one does not.
        for name, number, why in (("honest", "content: 2", 'streaks does not fit: "Content". Nothing was loaded.'), ("sly", "content: 1", "does not do the same as the recording")):
            tree = place / name
            shutil.copytree(first, tree)
            edit(tree / PACKAGE / "streaks.blood", "pub const WINDOW: u64 = 46", "pub const WINDOW: u64 = 60")
            edit(tree / PACKAGE / "streaks.blood", "build: 1, schema: 1, content: 1", f"build: 2, schema: 1, {number}")
            exe = build(tree, name)
            for game in GAMES:
                for command in (("trace",), ("seek", 0), ("seek", 90), ("fork", 90, 2)):
                    run(exe, game, *command, data=old[game], refused=why)
                # The run is still there for the build that made it.
                assert run(one, game, "trace", data=old[game]) == traces[game]
        edit(tree / PACKAGE / "extension.json", '"contract": 1', '"contract": 2')
        lock = (tree / "extensions.lock.json").read_bytes()
        run(extend, "pin", tree, refused="streaks is for contract 2, and this project has 1")
        assert (tree / "extensions.lock.json").read_bytes() == lock
        print("An upgrade with other rules was refused before it loaded anything. One that did not say so was refused by the comparison.")

        # Take it out. One line and the names of the package are all that go.
        plain = place / "plain"
        shutil.copytree(first, plain, ignore=lambda d, names: [n for n in names if Path(d) / n in (first / PACKAGE, first / WEB) or n == "games_tests.blood"])
        edit(plain / CLI / "main.blood", "chosen<streaks.Streaks>(args)", "chosen<extensions.Nothing>(args)")
        edit(plain / CLI / "package.blood", '\n        Dep { name: "streaks" }', "")
        edit(plain / "extensions/games/package.blood", '\n    test_deps: [Dep { name: "streaks" }]', "")
        for folder in (PACKAGE, WEB):
            edit(plain / "workspace.blood", f', "{folder}"', "")
        (plain / "extensions.json").write_text(json.dumps(dict(format=1, extensions=[], editor=[])))
        run(extend, "check", plain, refused="streaks is in extensions.lock.json and not in extensions.json")
        assert b"no gameplay package" in run(extend, "pin", plain)
        assert json.loads(run(extend, "export", plain, CLI, "linux-x86_64"))["extensions"] == []
        left = [str(p.relative_to(plain)) for p in plain.rglob("*") if p.suffix in (".blood", ".json") and "streaks" in p.read_text()]
        assert left == [], left
        none = build(plain, "none")
        for game, end in GAMES.items():
            # The same keys give the same game, and the file that the first build made without it.
            assert run(none, game, "record") == bare[game] == run(none, game, "bare", data=old[game])
            assert len(run(none, game, "trace", data=bare[game]).splitlines()) == end + 1
            run(none, game, "trace", data=old[game], refused='streaks does not fit: "Other". Nothing was loaded.')
            run(one, game, "trace", data=bare[game], refused='streaks does not fit: "Missing". Nothing was loaded.')
            assert json.loads(run(none, game, "labels", data=old[game]))[0]["label"]["name"] == "streaks"
        # And back again, with the lock from before.
        shutil.copytree(first / PACKAGE, plain / PACKAGE)
        for name in (CLI + "/main.blood", CLI + "/package.blood", "extensions.json", "extensions.lock.json"):
            shutil.copy(first / name, plain / name)
        edit(plain / "workspace.blood", f'"{CLI}"', f'"{CLI}", "{PACKAGE}"')
        run(extend, "check", plain)
        again = build(plain, "again")
        for game in GAMES:
            assert run(again, game, "record") == old[game] and run(again, game, "trace", data=old[game]) == traces[game]
        print("Both games went on without the package, were the same at each boundary, and took it back with the old runs.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
