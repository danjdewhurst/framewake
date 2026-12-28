#!/usr/bin/env bash
# Online preparation only. Supply a new private cache outside the repository.
set -euo pipefail
umask 077
work=${1:?absolute path to an empty private directory}
[[ "$work" == /* && -d "$work" && -z "$(ls -A "$work")" ]]
cd "$work"
fetch() {
    curl --fail --silent --show-error --location --proto '=https' "$1" -o "$2"
    echo "$3  $2" | sha256sum -c -
}
fetch https://codeload.github.com/jrouwe/JoltPhysics/tar.gz/23dadd0e603f1b321142d4c74df07fce85064989 \
    jolt.tar.gz e4a44a9bfdcdb1e47259b7a66a300d9f31daf1b28ec19617761c3aad7165b979
fetch https://storage.googleapis.com/webassembly/emscripten-releases-builds/linux/b412b6307e541b93dd93f01b61181e15c17302ec/wasm-binaries.tar.xz \
    sdk.tar.xz c0ed25c30e1d747072de0c9053cde27ca83a8d2424e8bc6b7d39dccf42fcba35
fetch https://registry.npmjs.org/playwright-core/-/playwright-core-1.56.1.tgz \
    playwright.tgz fa648e5442796d4160c68dcfc3914ed5224f147852264993e6376e29f0228238
mkdir sdk home
tar xzf jolt.tar.gz --strip-components=1 --wildcards --no-wildcards-match-slash '*/Jolt' '*/LICENSE'
tar xJf sdk.tar.xz --strip-components=1 -C sdk
tar xzf playwright.tgz
cat > emconfig <<'CONFIG'
BINARYEN_ROOT = '/work/sdk'
LLVM_ROOT = '/work/sdk/bin'
NODE_JS = '/tools/node'
CONFIG
