"""Compatibility launcher for the native Framewake CLI builder."""

import argparse
import os
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("--verify", action="store_true", help="also check, lint and run native tests")
    args = parser.parse_args()
    # Preserve the caller's working directory, including symlinks before '..'.
    cwd = os.getcwd()
    env = dict(os.environ, BLOOD_OFFLINE="1",
               PATH=os.pathsep.join(os.path.join(cwd, p) for p in os.get_exec_path()))
    command = ["blood", "run", "scaffoldbuild.main", "--release", "--"]
    if args.verify:
        command.append("--verify")
    command.append(os.path.join(cwd, args.output))
    try:
        return subprocess.run(command, cwd=Path(__file__).resolve().parents[1], env=env).returncode
    except OSError as error:
        parser.exit(1, f"framewake build: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
