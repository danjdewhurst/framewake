#!/usr/bin/env bash
# Run from a clean checkout. Everything executed here comes from this build.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p target
work=$(mktemp -d target/gantry-test.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
mkdir "$work/tmp" "$work/unpacked"
package=gantry-cli-experimental-linux-x86_64

python3 -B release/gantry.py "$work/first"
python3 -B release/verify_gantry.py "$work/first"
if python3 -B release/gantry.py "$work/first" 2>"$work/refusal"; then
    echo 'Replaced a published directory' >&2
    exit 1
fi
grep -q 'destination already exists' "$work/refusal"
(umask 077; TMPDIR="$work/tmp" python3 -B release/gantry.py "$work/second")
diff -r "$work/first" "$work/second"

python3 -B - "$work/first" "$work/short" <<'PY'
from pathlib import Path
import gzip, hashlib, tarfile, sys
source, target = map(Path, sys.argv[1:])
bundle, = source.glob("*.tar.gz")
raw = gzip.decompress(bundle.read_bytes())
with tarfile.open(bundle) as archive:
    offset = next(m.offset for m in archive if m.name.endswith("/yardcli"))
data = gzip.compress(raw[:offset] + bytes(1024) + raw[offset:], mtime=0)
target.mkdir()
(target / bundle.name).write_bytes(data)
(target / "SHA256SUMS").write_text(f"{hashlib.sha256(data).hexdigest()}  {bundle.name}\n")
PY
if python3 -B release/verify_gantry.py "$work/short" 2>"$work/marker"; then
    echo 'Accepted a file after the end of the archive' >&2
    exit 1
fi
grep -q 'Invalid archive end marker' "$work/marker"

tar -xzpf "$work/second/$package.tar.gz" -C "$work/unpacked"
compiler=$(realpath "$(command -v blood)")
for name in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do
    cmp "${compiler%/*}/$name" "$work/unpacked/$package/blood/$name"
done

# Substitute a valid capture of a different course. Refresh the manifest
# too, so the verifier must notice the wrong run inside the archive.
cp "$work/unpacked/$package/fall.gobs" "$work/unpacked/$package/held.gobs"
(
    cd "$work/second"
    tar -czf "$package.tar.gz" -C ../unpacked "$package"
    sha256sum "$package.tar.gz" > SHA256SUMS
)
if python3 -B release/verify_gantry.py "$work/second" 2>"$work/replaced"; then
    echo 'Accepted a different run as the held lift' >&2
    exit 1
fi
grep -q 'Cannot reproduce held.gobs' "$work/replaced"
echo 'Gantry downloads reproduced and a substituted history was rejected'
