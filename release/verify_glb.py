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


def verify(output, root):
    samples = ["fixtures/" + name for name in FIXTURES]
    original = unpack_kit(output, root, PACKAGE, ("glb", "asset-preview"), samples, "release/glb.md", "GLB")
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    os.environ["LC_ALL"] = "C"
    with tempfile.TemporaryDirectory() as directory:
        verify(args.output_dir, Path(directory).resolve())
    print(f"Verified {PACKAGE}.tar.gz")
