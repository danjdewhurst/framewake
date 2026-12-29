#!/bin/bash
# The caller owns the new temporary directory and its cleanup.
set -euo pipefail
unset CDPATH
[[ $# == 2 && -f $1 ]] || { echo "usage: $0 LINUX_ARCHIVE NEW_DIRECTORY" >&2; exit 2; }
mkdir -m 700 -- "$2"
cp -- "$1" "$2/kit.tar.gz"
cd -- "$2"
# Check the private copy we will extract and execute, irrespective of its filename.
echo '4726b2022571fc17691143aaff73d3183f59a0f21bb353333cc39d113e57258e  kit.tar.gz' | sha256sum --check --status || {
    echo 'Expected the published Framewake 0.38.0 Linux x86-64 archive' >&2
    exit 1
}
tar -xzf kit.tar.gz
