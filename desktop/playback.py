"""Test both Linux player loops with deterministic 512-frame audio pulls."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ["engine", "sound", "desktop", "draw", "starter/game", "starter/scene",
            "starter/play", "windpost/game", "windpost/scene", "windpost/player"]
BLOCK = 3200


def build(folder):
    for package in PACKAGES:
        dest = folder / package
        dest.mkdir(parents=True)
        for path in (ROOT / package).glob("*.blood"):
            shutil.copyfile(path, dest / path.name)
    shutil.copyfile(ROOT / "desktop/device.c", folder / "desktop/host.c")
    (folder / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(PACKAGES) + ' }\n')
    for game in ("play", "postplay"):
        subprocess.run(["blood", "build", game + ".main", "--release", "-o", game],
                       cwd=folder, check=True, timeout=120)


def check(folder, game):
    def run(hz, *args, events="", **flags):
        env = {"HZ": str(hz), "EVENTS": events, **flags}
        proc = subprocess.run(["./" + game, *args], cwd=folder, env=env,
                              capture_output=True, timeout=10, check=True)
        pcm = (folder / "device.pcm").read_bytes()
        stats = re.search(rb"peak (\d+) gaps (\d+) remaining (\d+)", proc.stderr)
        peak, gaps, remaining = map(int, stats.groups())
        clears = [(int(at), int(blocks)) for at, blocks in
                  re.findall(rb"clear (\d+) (\d+)", proc.stderr)]
        assert peak <= 4800 and gaps == 0, stats.group()
        if not events and not flags:
            assert remaining == 0 and clears == [(0, 0)]
        if "FAIL_WRITE" in flags:
            assert proc.stderr.count(b"Audio queue failed") == 1
        return proc.stdout, pcm, clears

    summary, reference, _ = run(60, "--demo")
    ticks, first, total = (1200, 54, 1232) if game == "play" else (583, 51, 614)
    assert len(reference) == total * BLOCK
    assert not any(reference[:first*BLOCK]) and any(reference[first*BLOCK:(first+1)*BLOCK])
    assert any(reference[(ticks-1)*BLOCK:ticks*BLOCK]) and any(reference[-2*BLOCK:])
    for hz in (30, 144, 15):
        result, pcm, _ = run(hz, "--demo")
        # At 15 Hz the first batch is three ticks. Two quiet blocks prime SDL.
        lead = 2 * BLOCK if hz == 15 else 0
        assert result == summary and pcm == bytes(lead) + reference
    for flags in ({"SILENT": "1"}, {"FAIL_WRITE": "1"}):
        assert run(60, "--demo", **flags)[:2] == (summary, b"")
    result, _, clears = run(60, "--demo", STALL="1")
    assert result == summary and clears[1] == (8, 6)

    # Pause mid-effect, resume, lose and regain focus, step back, then
    # resume or take over. Check every flush and that no old tail returns.
    events = "57:19,60:19,66:513,71:512,"
    expected = [(0, 0), (57, 55), (60, 55), (66, 60), (71, 60), (76, 64), (80, 64)]
    if game == "play":
        _, pcm, clears = run(60, events=events + "76:80,80:19,85:21,95:41,")
        expected += [(85, 68)]
    else:
        _, pcm, clears = run(60, "--demo", events=events + "76:54,80:23,85:7,95:21,100:41,")
        expected += [(85, 64), (95, 73)]
    assert clears == expected and pcm == reference[:55*BLOCK] + bytes(22*BLOCK)

    if game == "play":
        # Follow the recording until steering changes during the first pickup.
        (folder / "flight").write_text(json.dumps({"firefly": 1, "inputs": "." * 65}))
        _, pcm, clears = run(60, "--resume", "flight", "0", events="1:19,60:26,61:-26,65:41,")
        assert clears == [(0, 0), (1, 0), (60, 58)]
        assert pcm == reference[:58*BLOCK] + bytes(5*BLOCK)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        build(folder)
        for game in ("play", "postplay"):
            check(folder, game)
