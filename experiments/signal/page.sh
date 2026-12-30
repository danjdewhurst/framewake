#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
while IFS= read -r line; do
    case $line in
        '/* STYLE */') cat viewer.css ;;
        '/* BUNDLE */')
            printf 'const encoded="'
            base64 -w 0 "$1"
            printf '"\n'
            cat ../../effects3d/gl.mjs player.mjs viewer.mjs
            ;;
        *) printf '%s\n' "$line" ;;
    esac
done < index.html
