#!/usr/bin/env bash
# Build the native C binding outside the checkout. Only the preparation
# phase fetches data. Pass a previously prepared cache to skip the network.
set -euo pipefail
umask 077
if [[ $# -lt 1 || $# -gt 2 || $1 != /* || ! -d $1 || -n "$(ls -A -- "$1")" ]]; then
    echo "usage: bash prepare-native.sh /absolute/empty-directory [/absolute/cache]" >&2
    exit 2
fi
here=$(cd "$(dirname "$0")" && pwd -P)
out=$(cd "$1" && pwd -P)
cd "$out"
revision=b716d375efc0201003f0cd9ef7168eee0b62c177
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then
    queue=("$HOME/.local/bin/aiq" run --)
fi
mkdir ffi home build reg
if [[ $# == 2 ]]; then
    [[ $2 == /* ]]
    cp --reflink=auto "$2/upstream.tar.gz" .
    # Re-extract crates from their checked archives. Never reuse build scripts
    # or compiler outputs from a previous build directory.
    mkdir reg/registry
    cp -R --reflink=auto "$2/reg/registry/"{index,cache} reg/registry/
else
    curl -qfsSL --max-time 180 --max-filesize 124000000 --proto '=https' \
        "https://codeload.github.com/dimforge/rapier/tar.gz/$revision" -o upstream.tar.gz
fi
echo "67825e5487ff84582777132f1ede42e8b865984246825ba9de6ff07ed2a8fdb1  upstream.tar.gz" | sha256sum -c -
python3 -I -B - "$revision" <<'PY'
from pathlib import Path
import sys
import tarfile

with tarfile.open("upstream.tar.gz") as sources:
    for member in sources:
        if member.isdir():
            continue
        root, _, path = member.name.partition("/")
        if (root != "rapier-" + sys.argv[1] or not member.isfile() or
                any(part in ("", ".", "..") for part in path.split("/"))):
            raise ValueError(member.name)
        if path.split("/")[0] in {"assets", "website", ".github"}:
            continue
        dest = Path("ffi") / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("xb") as f:
            f.write(sources.extractfile(member).read())

# Restrict the pinned workspace to the C binding. The unrelated testbed
# uses a git patch. Preserve the upstream release profile and solver code.
manifest = Path("ffi/Cargo.toml")
text = manifest.read_text()
text = '[workspace]\nmembers = ["bindings/c/rapier3d-ffi"]\n' + text[text.index("exclude = ["):]
text = text[:text.index("[patch.crates-io]")] + text[text.index("[profile.release]"):]
manifest.write_text(text)
PY
cp "$here/native/Cargo.lock" ffi/
echo "7b377d5c839399a55d09bd90834d10b86d19a55a56bd67e4ac403097d835d510  ffi/Cargo.lock" | sha256sum -c -
cd ffi
if [[ $# == 1 ]]; then
    env -i PATH=/usr/bin:/bin HOME="$out/home" CARGO_HOME="$out/reg" \
        timeout 240 cargo fetch --locked --target x86_64-unknown-linux-gnu
fi
box=(bwrap --unshare-all --die-with-parent --new-session --clearenv
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin
    --proc /proc --dev /dev --tmpfs /tmp --tmpfs /home --dir /home/build
    --setenv HOME /home/build --setenv PATH /usr/bin:/bin --setenv CARGO_HOME /cache
    --setenv TMPDIR /tmp --setenv LANG C.UTF-8 --setenv CARGO_NET_OFFLINE true
    --setenv CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER /usr/bin/gcc
    --setenv CARGO_TARGET_DIR /build --bind "$out/reg" /cache --bind "$out/build" /build
    --ro-bind "$out/ffi" /src --chdir /src)
"${box[@]}" rustc --version
"${box[@]}" cargo tree --frozen -p rapier3d-ffi --features enhanced-determinism -e features -i rapier3d \
    | grep 'enhanced-determinism'
"${queue[@]}" timeout 720 /usr/bin/time -f 'compile %e s, %M KiB peak' \
    "${box[@]}" cargo build --frozen -j 2 -p rapier3d-ffi --release --lib --features enhanced-determinism
cd "$out"
wc -c build/release/librapier3d_ffi.so
sha256sum build/release/librapier3d_ffi.so
