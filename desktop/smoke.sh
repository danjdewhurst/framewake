#!/usr/bin/env bash
set -euo pipefail

# Keep the test's access to the renderer out of shipped desktop packages.
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/framewake-sdl.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work"/{desktop,sound}
cp "$root"/sound/*.blood "$work/sound/"
cp "$root"/desktop/{host,library,package,sdl,session,video}.blood "$root/desktop/smoke/host_tests.blood" "$work/desktop/"
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["sound", "desktop"] }' > workspace.blood
export BLOOD_OFFLINE=1
unset DISPLAY
blood check desktop
blood lint desktop
blood test desktop --engine native "$@"
