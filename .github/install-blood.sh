#!/usr/bin/env bash
# Use the same pinned Linux x86-64 compiler in every CI workflow.
set -euo pipefail
unset CDPATH
: "${RUNNER_TEMP:?}" "${GITHUB_PATH:?}"
mkdir "$RUNNER_TEMP/blood"
cd "$RUNNER_TEMP/blood"
curl --fail --location --silent --show-error --retry 3 \
    https://github.com/anomalyco/blood/releases/download/v0.0.25/blood-0.0.25-linux-x86_64.tar.gz -o blood.tar.gz
echo "0c5e90877eda2a174500dbe02f37b35b0c5e771a7e60919b3eb42cb517fd7e84  blood.tar.gz" | sha256sum -c -
tar -xzf blood.tar.gz
echo "$PWD" >> "$GITHUB_PATH"
