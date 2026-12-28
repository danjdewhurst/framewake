#!/usr/bin/env bash
set -euo pipefail
work=${1:?absolute cache directory}
shift
exec bwrap --unshare-all --die-with-parent --clearenv --ro-bind /usr /usr \
    --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$(node -p process.execPath)" /tools/node \
    --ro-bind "$PWD" /src --bind "$work" /work --chdir /work \
    --setenv PATH /tools:/usr/bin --setenv HOME /work/home --setenv EM_CONFIG /work/emconfig \
    --setenv EMCC_CORES 2 --setenv BINARYEN_CORES 2 "$@"
