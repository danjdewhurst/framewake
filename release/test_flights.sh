#!/usr/bin/env bash
# Exercise the actual report reader against paired, synthetic SDL logs.
set -euo pipefail
unset CDPATH
# shellcheck source=release/paths.sh
source "$(dirname -- "$0")/paths.sh"
framewake_anchor_paths
cd -P -- "$(dirname -- "$0")/checks"
export BLOOD_OFFLINE=1
work=$(mktemp -d "${TMPDIR:-/tmp}/framewake-flights.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
timeout 180 blood build flightreport.main --dev --frozen -o "$work/flightreport"
timeout 180 blood build flightcheck.main --dev --frozen -o "$work/flightcheck"
cd -- "$work"
PATH='' ./flightcheck
