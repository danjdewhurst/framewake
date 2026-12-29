"""Test the Linux host through offscreen SDL, then check saved recordings and the study."""
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile

if not __debug__:
    raise SystemExit("Verification requires assertions.")


def scene_colours(path):
    header, dims, maximum, rgb = path.read_bytes().split(b"\n", 3)
    w, h = (560, 360) if path.stem in ("small", "small-trace", "small-later", "unpaired") else (1280, 760)
    assert header == b"P6" and maximum == b"255" and dims == f"{w} {h}".encode(), path
    assert len(rgb) == w*h*3, path
    # Sample the middle of each viewport. Avoid text outside it and the
    # divider. Do not require an exact colour match between GL drivers.
    scale = w // 560
    return [len({rgb[i:i+3] for y in range(28*scale, h-120*scale, 3)
                 for i in range(3*(y*w+x+8), 3*(y*w+x+w//2-8), 9)})
            for x in (0, w//2)]


def test(root, scratch):
    def launch(*args, reject=False):
        result = subprocess.run([root/"jumpview", *args], cwd=scratch, timeout=30,
                                env=dict(os.environ, SDL_VIDEODRIVER="offscreen", LIBGL_ALWAYS_SOFTWARE="1"),
                                capture_output=True, text=True)
        assert result.returncode == (1 if reject else 0), (args, result.stderr)
        if reject and args[0] != "--test":
            assert "Cannot open or validate jump" in result.stderr
        return result.stdout

    probe = ("--test", root/"trial.pack", "proof")
    print(launch(*probe).strip())
    out = scratch/"proof"
    launch(*probe, reject=True)
    for dest, sample in (("original", "original"), ("revision", "trial"),
                         ("before", "trial"), ("later", "later")):
        saved = out / (dest+".gscn")
        assert stat.S_IMODE(saved.stat().st_mode) == 0o600
        assert saved.read_bytes() == (root/(sample+".gscn")).read_bytes()
    assert not list(out.glob(".jump-*")) and not (out/"empty.gscn").exists()
    report = subprocess.check_output([root/"yardcli", "--compare", "original.gscn", "revision.gscn"],
                                     cwd=out, timeout=10, text=True)
    assert "Courier differences=40, first=59, last=98." in report
    assert "Unpaired boundaries on left=82, right=0." in report
    observed = subprocess.check_output([root/"yardcli", "--observe", "later.gscn"], cwd=out, timeout=10)
    assert observed == (root/"later.gobs").read_bytes()
    study = out/"jump.fjmp"
    assert stat.S_IMODE(study.stat().st_mode) == 0o600
    report = subprocess.check_output([root/"deckcli", "--inspect-study", study], cwd=out, timeout=10)
    assert report.splitlines()[0] == b"FJMP 1, mode=timing, boundary=180, undo=59, flags=7."
    reference = subprocess.check_output([root/"deckcli", "--study", "180", "original.pack",
                                         "trial.pack", "--later"], cwd=root, timeout=10)
    # The host chose its own undo boundary and view. All packs and histories must match.
    assert study.read_bytes()[36:-4] == reference[36:-4]
    launch("--test", study, "reopened")
    reopened = scratch/"reopened"
    assert (reopened/"jump.fjmp").read_bytes() == study.read_bytes()
    assert scene_colours(reopened/"opened.ppm")[0] == 2
    assert min(scene_colours(reopened/"undo.ppm")) > 10
    for view in ("large", "small", "later", "small-later"):
        assert min(scene_colours(out/f"{view}.ppm")) > 100
    for view in ("trace", "small-trace"):
        assert scene_colours(out/f"{view}.ppm") == [4, 4]
    assert min(scene_colours(out/"side.ppm")) > 10
    assert scene_colours(out/"unpaired.ppm") == [4, 2]
    missing, live = scene_colours(out/"reverse.ppm")
    assert missing == 2 and live > 100

    # All bad inputs must fail before entering the interactive loop.
    damaged = scratch/"bad.fjmp"
    for data in (study.read_bytes()[:-1], bytes(2097153)):
        damaged.write_bytes(data)
        launch(damaged, reject=True)
    launch(study, root/"trial.pack", reject=True)
    launch(root/"original.pack", study, reject=True)
    bad = scratch/"bad.pack"
    raw = bytearray((root/"original.pack").read_bytes())
    for invalid in (b"", raw[:-1], raw[:-4], bytes(47038*4)):
        bad.write_bytes(invalid)
        launch(bad, reject=True)
    struct.pack_into("<i", raw, 8, 2147483647)
    bad.write_bytes(raw)
    launch(root/"original.pack", bad, reject=True)
    bad.unlink()
    os.mkfifo(bad)
    launch(bad, reject=True)
    bad.unlink()
    bad.symlink_to(root/"trial.pack")
    launch(bad, reject=True)
    launch(out, reject=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(sys.argv[1]).resolve(), Path(tmp))
