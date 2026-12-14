#!/usr/bin/env bash
# Run a command inside the tool container, with the repository mounted at
# /work.  Without arguments an interactive shell is opened.
#
#   env/run.sh python3 common/flow/run_all.py
#   env/run.sh yosys -V
#   env/run.sh                      # interactive shell
#
# Files written by the container belong to the calling user.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(dirname "$here")"
# shellcheck disable=SC1091
. "$here/image.conf"

docker image inspect "$IMAGE" >/dev/null 2>&1 || "$here/build.sh"

# (no empty arrays: bash 3.2, the default on macOS, rejects them under set -u)
opts=(--rm --platform "$PLATFORM")
if [ -t 0 ] && [ -t 1 ]; then opts+=(-it); fi
if [ "$#" -eq 0 ]; then set -- bash; fi

# MSYS_NO_PATHCONV: keep Git Bash on Windows from rewriting /work.
MSYS_NO_PATHCONV=1 exec docker run "${opts[@]}" \
    --user "$(id -u):$(id -g)" \
    -v "$root:/work" -w /work \
    "$IMAGE" "$@"
