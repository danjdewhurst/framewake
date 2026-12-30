#!/usr/bin/env bash
# Run from a clean checkout. Everything executed here comes from this build.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p target
work=$(mktemp -d target/gantry-test.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
mkdir "$work/tmp" "$work/unpacked"
package=gantry-cli-experimental-linux-x86_64

# Exercise the documented build with only the compiler and OS tools on
# PATH. Use a private home so user scripts cannot supply missing tools.
mkdir "$work/bin" "$work/home"
for name in bash sh env cat cp dirname git mkdir mktemp mv realpath rm sed sha256sum tar timeout uname \
            blood clang ld ld.lld strip readelf; do
    tool=$(type -P "$name")
    [[ $tool == /* ]] || tool="$PWD/$tool"
    ln -s "$tool" "$work/bin/$name"
done
mkdir "$work/bad" "$work/here" "$work/here"$'\n'
printf '%s\n' '#!/bin/sh' 'echo "blood 0.0.25 bad"' 'exit 1' > "$work/bad/blood"
chmod +x "$work/bad/blood"
if PATH="$PWD/$work/bad:$PATH" bash release/gantry.sh "$work/unused" 2>"$work/error"; then exit 1; fi
grep -q 'cannot read Blood version' "$work/error"
rm "$work/bad/blood"
cat > "$work/bad/git" <<'SH'
#!/bin/sh
"$REAL_GIT" "$@" || exit 1
test "$1" != log
SH
chmod +x "$work/bad/git"
if REAL_GIT="$(type -P git)" PATH="$PWD/$work/bad:$PATH" bash release/gantry.sh "$work/unused" 2>"$work/error"; then exit 1; fi
grep -q 'cannot read source revision' "$work/error"
[[ ! -e $work/unused ]]

# Command substitution would strip the newline and select the other directory.
(
    root=$PWD
    cd "$work/here"$'\n'
    XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}" HOME="$root/$work/home" PATH="../bin" \
        bash "$root/release/gantry.sh" first
)
[[ ! -e "$work/here/first" ]]
mv "$work/here"$'\n/first' "$work/first"
python3 -B release/verify_gantry.py "$work/first"
if bash release/gantry.sh "$work/first" 2>"$work/refusal"; then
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

# Refresh the manifest too. Each failure must come from the file contents.
reject_change() {
    (
        cd "$work/second"
        tar -czf "$package.tar.gz" -C ../unpacked "$package"
        sha256sum "$package.tar.gz" > SHA256SUMS
    )
    if python3 -B release/verify_gantry.py "$work/second" 2>"$work/replaced"; then
        echo "Missed a changed file. Expected $1" >&2
        exit 1
    fi
    grep -Fq "$1" "$work/replaced"
}

tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked"
root=$work/unpacked/$package
printf . > "$root/blood/LICENSE"
reject_change 'Wrong Blood notice: LICENSE'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/blood/LICENSE"
git rev-parse HEAD > "$root/README.md"
reject_change 'Wrong Gantry guide'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/README.md"
cp "$root/original.pack" "$root/visual.pack"
reject_change 'Wrong deck pack: visual.pack'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/visual.pack"
for extension in gscn gobs; do
    cp "$root/original.$extension" "$root/trial.$extension"
    reject_change "Cannot reproduce trial.$extension"
    tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/trial.$extension"
done
cp "$root/trial.gscn" "$root/landing.gscn"
reject_change 'Wrong press edit: landing.gscn'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/landing.gscn"
cp "$root/delivered.gobs" "$root/held-early.gobs"
reject_change 'Cannot reproduce held-early.gobs'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/held-early.gobs"
cp "$root/fall.gobs" "$root/held.gobs"
reject_change 'Cannot reproduce held.gobs'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/held.gobs"
for extension in gscn gobs; do
    cp "$root/catch.$extension" "$root/touchdown.$extension"
    reject_change "Cannot reproduce touchdown.$extension"
    tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/touchdown.$extension"
    cp "$root/touchdown.$extension" "$root/no-jump.$extension"
    reject_change "Cannot reproduce no-jump.$extension"
    tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/no-jump.$extension"
done
cp "$root/to-deck2.bin" "$root/forward.bin"
reject_change 'Wrong controls: forward.bin'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/forward.bin"
# Removing the press still lands on deck 2. Rebuild both files to match the altered controls.
(
    cd "$root"
    printf '\001%.0s' {1..18} > to-deck2.bin
    ./yardcli --drive catch.gscn 32 to-deck2.bin > touchdown.gscn
    ./yardcli --observe touchdown.gscn > touchdown.gobs
)
reject_change 'Wrong controls: to-deck2.bin'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" \
    "$package/to-deck2.bin" "$package/touchdown.gscn" "$package/touchdown.gobs"
# Keep the study valid but select the wrong boundary.
(cd "$root" && ./deckcli --study 60 original.pack trial.pack --later > edge.fjmp)
reject_change 'Cannot reproduce edge.fjmp'
echo 'Gantry downloads reproduced. Verification rejected modified notices, guide, pack, history and study.'
