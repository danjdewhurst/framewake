"""Compatibility launcher for the offline Gantry builder."""

import os
from pathlib import Path
import sys

if __name__ == "__main__":
    os.execvp("bash", ["bash", str(Path(__file__).resolve().with_suffix(".sh")), *sys.argv[1:]])
