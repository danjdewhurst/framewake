#!/bin/sh
set -eu
cd "$(dirname "$0")"
export BLOOD_THREADS=2 LP_NUM_THREADS=2
export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-offscreen}"
exec python3 report.py --run
