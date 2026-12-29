#!/usr/bin/env bash
# Compile the same external Blood program against the public kit and
# current sources. Never fetch dependencies or write inside the checkout.
set -euo pipefail
unset CDPATH
if [[ $# != 1 || ! -f $1 ]]; then
    echo 'usage: bash release/test_compat.sh PATH_TO_0.38.0_LINUX_ARCHIVE' >&2
    exit 2
fi
[[ $(blood --version) == 'blood 0.0.25 '* ]]
root=$(cd "$(dirname "$0")/.." && pwd -P)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/framewake-compat.XXXXXXXX")
tmp=$(cd -- "$tmp" && pwd -P)
trap 'rm -rf -- "$tmp"' EXIT
cp -- "$1" "$tmp/kit.tar.gz"
cd "$tmp"
export TMPDIR=$tmp
# Verify the copy we will extract and execute, irrespective of its filename.
echo '4726b2022571fc17691143aaff73d3183f59a0f21bb353333cc39d113e57258e  kit.tar.gz' | sha256sum --check --status || {
    echo 'Expected the published Framewake 0.38.0 Linux x86-64 archive' >&2
    exit 1
}
tar -xzf kit.tar.gz
kit=$PWD/framewake-linux-x86_64
tool=$kit/framewake
env -i PATH= "$tool" new route --template windpost
cp "$kit/fall.fwmr" fall
for game in windpost tidewatch; do
    env -i PATH= "$tool" assets "$game" pack > "$game"
done

export BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1
consumer() (
    local dst=$PWD/$1 src=$2
    mkdir "$dst"
    cd "$dst"
    for p in engine draw sound desktop assets; do
        mkdir "$p"
        cp "$src/$p"/*.blood "$p/"
    done
    mkdir oldgame
    cp "$root"/release/compat/*.blood oldgame/
    cat > workspace.blood <<'BLOOD'
Workspace {
    toolchain: "0.0.25"
    members: ["engine", "draw", "sound", "assets", "desktop", "oldgame"]
}
BLOOD
    export XDG_CACHE_HOME=$dst-cache
    blood check oldgame
    blood lint oldgame
    blood test oldgame --engine native --dev
    blood test oldgame --engine native --release
    blood test oldgame --engine native --release --guard
    blood build oldgame.main --release -o "$dst/consumer"
)
consumer old "$PWD/route/vendor"
consumer current "$root"

for name in timeline solid ledge ceiling landing; do
    old/consumer "$name" > "$name"
    current/consumer "$name" > current/output
    cmp "$name" current/output
done
for name in timeline solid ledge ceiling landing fall windpost tidewatch; do
    echo "Reading 0.38.0 $name"
    cp "$name" original
    old/consumer "$name" "$name"
    current/consumer "$name" "$name"
    cmp "$name" original
    head -c -1 "$name" > short
    status=0
    current/consumer "$name" short > rejected || status=$?
    if [[ $status != 1 || -s rejected ]]; then
        echo "Expected a clean refusal of truncated $name, got status $status" >&2
        exit 1
    fi
done
echo 'Both consumers accepted all eight files and the candidate rejected all truncations.'
