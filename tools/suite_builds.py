"""Change real game code and built-in data only in a temporary offline build."""

from base64 import b64encode
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("engine", "draw", "sound", "inspection", "recording", "crossing", "minimal/game",
            "minimal/recording", "minimal/scene", "studio/session", "studio/levels", "studio/projects",
            "tools", "births", "view2d", "view2d/fernway")


def change(path, old, new):
    text = path.read_text()
    assert text.count(old) == 1, path
    path.write_text(text.replace(old, new))


def main():
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("usage: python3 -IB tools/suite_builds.py PATH_TO_WAKE")
    baseline = Path(sys.argv[1]).resolve()
    with TemporaryDirectory(prefix="suite-builds-") as tmp:
        work = Path(tmp)/"source"
        env = dict(os.environ, BLOOD_OFFLINE="1", XDG_CACHE_HOME=tmp)
        for name in PACKAGES:
            (work/name).mkdir(parents=True, exist_ok=True)
            for file in (ROOT/name).glob("*.blood"):
                shutil.copyfile(file, work/name/file.name)
        (work/"workspace.blood").write_text(
            'Workspace { toolchain: "0.0.25", members: ' + json.dumps(PACKAGES) + ' }\n')

        def build(*args):
            subprocess.run(["blood", "build", *args, "--release"], cwd=work, env=env, check=True, timeout=180)

        def invoke(*args, status=0):
            result = subprocess.run(args, env={}, cwd=work, capture_output=True, timeout=15)
            assert result.returncode == status, (args, result.stderr, result.stdout[:200])
            return json.loads(result.stdout)

        cases = work/"cases"
        cases.mkdir()
        for game in ("mote", "crossing"):
            invoke(baseline, "studio", "record", game, game+".fwrn")
            invoke(baseline, "suite", "save", game+".fwrn", "cases/"+game+".fwcase")
        saved = {p: p.read_bytes() for p in cases.iterdir()}
        assert invoke(baseline, "suite", "run", "cases", "initial")["pass"] == 2

        # Agree again one tick later. Leave all IDs and the final state unchanged.
        move = "let next = origin.plus(requested)"
        altered = move + "\n    if s.tick == 11 { next.x += 1 }\n    if s.tick == 12 { next.x -= 1 }"
        change(work/"minimal/game/game.blood", move, altered)
        change(work/"crossing/course.blood", "pier(0, 200, 132)", "pier(0, 200, 133)")
        build("wake.main", "-o", "changed")
        # The regular Studio reader must still reject non-reproducible history.
        assert invoke("./changed", "studio", "inspect", "mote.fwrn", status=1)["code"] == "incompatible"
        result = invoke("./changed", "suite", "run", "cases", "result", status=1)
        harbour, pond = result["cases"]
        assert harbour["status"] == "missing" and harbour["reason"] == "changed_assets"
        assert pond["fields"] == dict(first=12, last=12, changed=1, same=124, unknown=0)
        assert pond["events"]["same"] == 125 and pond["first"]["tick"] == 11
        assert invoke("./changed", "suite", "run", "result", "repeat", status=1)["cases"][0]["first"] == pond["first"]
        assert invoke(baseline, "suite", "run", "result", "fixed")["pass"] == 1

        def wasm_result(name, status):
            build("projects", "--target", "wasm32-unknown-unknown", "--emit", "cdylib", "-o", name+".wasm")
            module = b64encode((work/(name+".wasm")).read_bytes())
            (work/"module.html").write_bytes(b'<script id="projectWasm">' + module + b'</script>')
            return invoke(shutil.which("node"), ROOT/"tools/suite.mjs", "cases", name+"-wasm", "module.html", status=status)

        assert wasm_result("changed", 1) == result

        # Restore both games. Change only the installed game and build IDs.
        change(work/"minimal/game/game.blood", altered, move)
        change(work/"crossing/course.blood", "pier(0, 200, 133)", "pier(0, 200, 132)")
        change(work/"studio/projects/harbour.blood", "game: 2, build: 1", "game: 3, build: 1")
        change(work/"studio/projects/pond.blood", "game: 1, build: 1", "game: 1, build: 3")
        build("wake.main", "-o", "incompatible")
        missing = invoke("./incompatible", "suite", "run", "cases", "missing", status=2)
        assert [c["reason"] for c in missing["cases"]] == ["incompatible_game", "incompatible_build"], missing
        assert missing["missing"] == 2 and wasm_result("incompatible", 2) == missing
        assert saved == {p: p.read_bytes() for p in cases.iterdir()}

        # Flipping the low ASCII bit 0x02 in the producer ID cannot turn
        # the incompatible Mote case into evidence for this build.
        damaged = work/"damaged"
        damaged.mkdir()
        source = saved[cases/"mote.fwcase"]
        copy = source.replace(b'"build":1', b'"build":3', 1)
        assert json.loads(copy)["target"]["build"] == 3
        (damaged/"mote.fwcase").write_bytes(copy)
        result = invoke("./incompatible", "suite", "run", "damaged", "native-id", status=2)
        assert result["cases"][0]["reason"] == "invalid_expectations"
        assert result == invoke(shutil.which("node"), ROOT/"tools/suite.mjs",
                                "damaged", "wasm-id", "module.html", status=2)
        print("Native and Wasm caught only boundary 12 of 0–124. Changed pier, game ID and build stayed unknown.")


if __name__ == "__main__":
    main()
