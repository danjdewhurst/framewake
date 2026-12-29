#!/usr/bin/env bash
# Keep the compiler, Blender and user packages out of the source kit tests.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p target
work=$(mktemp -d target/deck-kit.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
mkdir "$work/tools" "$work/other path" "$work/extracted"
ln -s "$(command -v git)" "$work/tools/git"
python=$(command -v python3)
kit() {
    PATH="$PWD/$work/tools" "$python" -E -B -S release/assets3d.py "$@"
}
kit build "$work/first"
kit verify "$work/first"
if kit build "$work/first" 2>"$work/error"; then exit 1; fi
grep -q 'Destination already exists' "$work/error"
(umask 077; TMPDIR="$PWD/$work/other path" kit build "$work/second")
diff -r "$work/first" "$work/second"

package=framewake-assets3d-experimental
tar -xzf "$work/first/$package.tar.gz" -C "$work/extracted"
(
    cd "$work/extracted/$package"
    PATH='' "$python" -E -B -S convert.py check fixtures/beacon.glb > ../report
    PATH='' "$python" -E -B -S convert.py build fixtures/beacon.glb light.pack | cmp - ../report
    test "$(wc -c <light.pack)" = 18156
)

# Recompute each checksum so these cases reach the archive checks.
"$python" -E -B -S - "$work" <<'PY'
import gzip
import hashlib
from pathlib import Path
import sys
import tarfile

root = Path(sys.argv[1])
bundle, = (root / "first").glob("*.tar.gz")
raw = gzip.decompress(bundle.read_bytes())
with tarfile.open(bundle) as archive:
    members = {Path(m.name).name: m for m in archive if m.isfile()}

def changed(label, data):
    folder = root / label
    folder.mkdir()
    payload = gzip.compress(data, mtime=0)
    (folder / bundle.name).write_bytes(payload)
    (folder / "SHA256SUMS").write_text(f"{hashlib.sha256(payload).hexdigest()}  {bundle.name}\n")

for name in ("convert.py", "README.md", "LICENSE", "beacon.glb"):
    copy = bytearray(raw)
    copy[members[name].offset_data] ^= 1
    changed(name, copy)
offset = members["test_convert.py"].offset
changed("early", raw[:offset] + bytes(1024) + raw[offset:])
PY
for name in convert.py README.md LICENSE beacon.glb early; do
    if kit verify "$work/$name" 2>"$work/error"; then exit 1; fi
    grep -Eq 'Changed source or guide|Invalid archive end' "$work/error"
done
echo 'Reproducible source kit, offline extraction and changed archives passed'
