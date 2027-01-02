#!/usr/bin/env bash
# Build Crossing.app and the developer tools on a Mac with Apple silicon.
# usage: bash macos/build.sh SDL2.framework NEW_FOLDER
set -euo pipefail
[[ $# == 2 ]] || { echo "usage: bash macos/build.sh SDL2.framework NEW_FOLDER" >&2; exit 2; }
[[ $(uname -sm) == "Darwin arm64" ]] || { echo "Build this on a Mac with Apple silicon" >&2; exit 1; }
[[ -f $1/SDL2 ]] || { echo "No SDL2 in $1" >&2; exit 1; }
[[ ! -e $2 ]] || { echo "$2 is there already" >&2; exit 1; }
sdl=$(cd "$1" && pwd) parent=$(cd "$(dirname "$2")" && pwd)
out=$parent/$(basename "$2")
cd "$(dirname "$0")/.."
blood=$(command -v blood)
[[ $(blood --version) == 'blood 0.0.25 '* ]] || { echo "Expected Blood 0.0.25" >&2; exit 1; }
# The notices are next to the compiler.
home=$(dirname "$(readlink -f "$blood")")
export BLOOD_OFFLINE=1

work=$(mktemp -d "$parent/.framewake-macos.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
app=$work/Crossing.app/Contents tools=$work/tools
mkdir -p "$app/MacOS" "$app/Frameworks" "$app/Resources" "$tools"
blood build player.main --release -o "$app/MacOS/Crossing"
blood build wake.main --release -o "$tools/wake"
blood build headless.main --release -o "$tools/firefly-headless"
blood build play.main --release -o "$tools/firefly"
blood build bayplay.main --release -o "$tools/beacon-bay"
blood run scaffoldbuild.main --release -- --2d "$tools/framewake"
cp macos/Info.plist "$app/"
mkdir "$work/icon.iconset"
for size in 16 32 128 256 512; do
    sips -z $size $size site/public/icon-512.png --out "$work/icon.iconset/icon_${size}x$size.png" > /dev/null
done
iconutil -c icns "$work/icon.iconset" -o "$app/Resources/Crossing.icns"
rm -r "$work/icon.iconset"
{
    cat LICENSE
    for name in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do printf '\n== Blood: %s\n\n' "$name"; cat "$home/$name"; done
    printf '\n== SDL2\n\n'
    cat "$sdl/Resources/License.txt"
} > "$app/Resources/NOTICES.txt"
cp "$app/Resources/NOTICES.txt" "$tools/"
# One file of the framework is enough. The program looks for it here first.
for folder in "$app/Frameworks" "$tools"; do
    lipo "$sdl/SDL2" -thin arm64 -output "$folder/libSDL2-2.0.0.dylib"
    codesign --force --sign - "$folder/libSDL2-2.0.0.dylib"
done
# A signature without a name. It lets this Mac run the app, and no other one trust it.
codesign --force --sign - "$work/Crossing.app"
codesign --verify --deep --strict "$work/Crossing.app"
chmod 755 "$work"
mv "$work" "$out"
trap - EXIT
echo "Built $out/Crossing.app and $out/tools"
