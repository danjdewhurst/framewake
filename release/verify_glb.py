"""Verify a trusted GLB kit against the current checkout, then run both tools."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from check_kit import require, unpack_kit

PACKAGE = "framewake-glb-experimental-linux-x86_64"
SOURCE = Path("experiments/assets3d")
MODELS = ("beacon", "original", "visual", "trial")
FIXTURES = ("grid.png", "SHA256SUMS", *(name + ".glb" for name in MODELS))


def verify_viewer(commit, page):
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory).resolve()
        source = work / "source"
        rebuilt = work / "deck.html"
        env = dict(os.environ, BLOOD_OFFLINE="1", XDG_CACHE_HOME=str(work / "cache"),
                   TMPDIR=str(work), VIEWERPACK_DB=str(work / "viewerpack-db"))
        env.pop("BLOOD_CPU", None)
        # Keep the caller's tools when the rebuild enters its own source tree.
        # Let the OS follow symlinks before any subsequent ".." component.
        paths = [os.path.join(os.getcwd(), entry) for entry in os.get_exec_path()]
        require(all(os.pathsep not in path for path in paths), "cannot anchor PATH in this directory")
        env["PATH"] = os.pathsep.join(paths)
        subprocess.run(["bash", "release/source.sh", commit, source],
                       env=env, check=True, timeout=60)
        subprocess.run(["bash", SOURCE / "viewer.sh", rebuilt], cwd=source,
                       env=env, check=True, timeout=900)
        require(rebuilt.read_bytes() == page, "deck.html differs from the source build")


def verify(output, root, viewer=False):
    samples = ["fixtures/" + name for name in FIXTURES]
    original = unpack_kit(output, root, PACKAGE, ("glb", "asset-preview"), samples,
                          "release/glb.md", "GLB", verify_viewer=verify_viewer if viewer else None)
    for name in samples:
        require(original[name] == (SOURCE / name).read_bytes(), f"Wrong fixture: {name}")

    def run(*args):
        return subprocess.check_output(["./glb", *args], cwd=root, env={"PATH": ""},
                                       stdin=subprocess.DEVNULL, timeout=10)

    # The manifest contains the four output packs as well as the five inputs.
    manifest = original["fixtures/SHA256SUMS"].decode("ascii").splitlines()
    for name in MODELS:
        model = f"fixtures/{name}.glb"
        pack = name + ".pack"
        reference = subprocess.check_output(
            [sys.executable, "-EB", SOURCE / "convert.py", "check", root / model], timeout=10)
        report = run("check", model)
        require(json.loads(report) == json.loads(reference), f"Wrong report: {name}")
        require(run("build", model, pack) == report, f"Inconsistent build report: {name}")
        data = (root / pack).read_bytes()
        require(run("pack", model) == data, f"Wrong streamed pack: {name}")
        require(f"{hashlib.sha256(data).hexdigest()}  {pack}" in manifest, f"Wrong pack: {name}")

    subprocess.run([sys.executable, "-EB", SOURCE / "test_preview.py", "--kit", root],
                   check=True, env={"PATH": "", "TMPDIR": str(root)}, stdin=subprocess.DEVNULL, timeout=60)
    for name, data in original.items():
        require((root / name).read_bytes() == data, f"Modified kit file: {name}")

    subprocess.run([sys.executable, "-EB", SOURCE / "test_importer.py", root / "glb"],
                   check=True, timeout=120)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--viewer", action="store_true", help="also rebuild and compare deck.html")
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    os.environ.update(LC_ALL="C", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    with tempfile.TemporaryDirectory() as directory:
        verify(args.output_dir, Path(directory).resolve(), args.viewer)
    print(f"Verified {PACKAGE}.tar.gz" + (" and deck.html" if args.viewer else ""))
