"""Compatibility launcher and helpers for the independent release checks."""

import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def check_glibc(binary):
    info = output("readelf", "--version-info", binary)
    versions = re.findall(r"Name: GLIBC_(\S+)", info)
    # Reject nonnumeric requirements too, including GLIBC_ABI_DT_RELR.
    if not versions or any(not re.fullmatch(r"\d+(\.\d+)+", v)
                           or tuple(map(int, v.split("."))) > (2, 34) for v in versions):
        raise SystemExit(f"{binary} exceeds glibc 2.34 or has unknown requirements: {versions}")


if __name__ == "__main__":
    os.execvp("bash", ["bash", str(ROOT / "release/build.sh"), *sys.argv[1:]])
