#!/usr/bin/env bash
# Release tools change directories before invoking the compiler. Anchor
# each search entry at the caller, preserving symlink and .. lookup order.
framewake_anchor_paths() {
    local search="$PATH:" part here
    cd -P -- .
    here=$PWD
    PATH=
    while [[ -n $search ]]; do
        part=${search%%:*}
        search=${search#*:}
        if [[ $part != /* ]]; then
            if [[ $here == *:* ]]; then echo "cannot anchor PATH in this directory" >&2; return 2; fi
            part="$here/$part"
        fi
        PATH+="${PATH:+:}$part"
    done
    if [[ -n ${TMPDIR:-} ]]; then
        IFS= read -r -d '' TMPDIR < <(realpath -ez -- "$TMPDIR") || {
            echo "invalid TMPDIR" >&2
            return 2
        }
    fi
}
