"""Exercise the live player loop against a failing SDL audio queue and renderer."""

import json
import os
from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ["engine", "draw", "sound", "desktop", "crossing", "player"]


def build(folder):
    for package in PACKAGES:
        (folder / package).mkdir()
        for path in (ROOT / package).glob("*.blood"):
            (folder / package / path.name).write_bytes(path.read_bytes())
    (folder / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(PACKAGES) + ' }\n'
    )
    (folder / "desktop/host.c").write_text(
        "#define fw_open real_open\n"
        + (ROOT / "desktop/host.c").read_text()
        + (ROOT / "player/failures.c").read_text()
    )
    subprocess.run(
        ["blood", "build", "player.main", "--release", "-o", "game"],
        cwd=folder, check=True, timeout=120,
    )


def check(folder):
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}
    for key in ("DISPLAY", "FAIL_VIDEO", "FAIL_WRITE"):
        env.pop(key, None)
    for write in ("1", "2"):
        for video in (False, True):
            flags = {"FAIL_WRITE": write}
            if video:
                flags["FAIL_VIDEO"] = "1"
            run = subprocess.run(
                ["./game", "--record"], cwd=folder, env={**env, **flags},
                capture_output=True, timeout=5,
            )
            assert run.returncode == int(video), run
            assert run.stderr.count(b"Audio queue failed") == 1, run
            assert run.stderr.count(b"Saved the last valid route") == int(video), run
            assert json.loads(run.stdout)["inputs"] == [2] * 8, run
            (folder / "route.json").write_bytes(run.stdout)
            replay = subprocess.check_output(
                ["./game", "--replay", "route.json"], cwd=folder, env=env, timeout=5,
            )
            assert replay == b"Boundary 8 | Outcome.Playing\n", replay
    print("Replayed all eight ticks after each audio and display fault combination.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        build(Path(tmp))
        check(Path(tmp))
