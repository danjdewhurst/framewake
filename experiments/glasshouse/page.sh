#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
cat index.html
printf '<script type="module">\nconst wasmData="'
base64 -w0 "$1"
printf '"\nconst sceneData="'
base64 -w0 "$2"
printf '"\n'
cat ../../effects3d/gl.mjs walk.mjs
printf '</script>\n</html>\n'
