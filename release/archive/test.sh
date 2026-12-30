#!/bin/bash
set -euo pipefail
unset CDPATH
# shellcheck source=release/paths.sh
source "$(dirname -- "$0")/../paths.sh"
framewake_anchor_paths
cd -P -- "$(dirname -- "$0")"
export BLOOD_OFFLINE=1
work=$(mktemp -d "${TMPDIR:-/tmp}/framewake-archive.XXXXXXXX")
work=$(cd "$work" && pwd -P)
trap 'rm -rf -- "$work"' EXIT
timeout 180 blood build releasepack.main --release --frozen -o "$work/releasepack"
(cd ../checks && timeout 180 blood build packcheck.main --dev --frozen -o "$work/packcheck")
(cd "$work" && PATH='' ./packcheck)

# Stop at the compiler boundary. An unknown profile must not start a
# compiler and a failed native build must not reach recording or publication.
mkdir -p "$work/source/target" "$work/source/release/assist" "$work/bin"
cp "$work/releasepack" "$work/source/target/"
cat > "$work/bin/blood" <<'SH'
#!/bin/sh
test "$BLOOD_CPU" = generic && test "$BLOOD_DIRECT_LD" = 0 &&
    test "$BLOOD_CC" = "$BLOOD_RELEASE_CC" && test -x "$BLOOD_CC" || exit 2
printf '%s\n' "$@" > target/attempted
exit 1
SH
chmod +x "$work/bin/blood"
cp ../cc "$work/source/release/cc"
echo 'touch recorded' > "$work/source/release/assist/build.sh"
(
    cd "$work/source/target"
    export PATH="$work/bin:$PATH"
    for profile in unknown 2d; do
        if ./releasepack --build -- HEAD 1 . "$profile" out 2>error; then exit 1; fi
        [[ ! -e out && ! -e recorded ]]
        if [[ $profile == unknown ]]; then
            grep -Fq 'Expected 2d or full' error
            [[ ! -e attempted ]]
        else
            grep -Fxq -- '--2d' attempted
        fi
    done
)
