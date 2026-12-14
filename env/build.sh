#!/usr/bin/env bash
# Build the tool image (a few minutes the first time, needs network access).
#   env/build.sh            build if the image does not exist yet
#   env/build.sh --force    rebuild from scratch
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
. "$here/image.conf"

command -v docker >/dev/null 2>&1 || {
    echo "ERROR: docker not found.  Install Docker Desktop (Windows / macOS) or" >&2
    echo "       Docker Engine (Linux) and make sure 'docker version' works." >&2
    exit 1
}
docker version --format '{{.Server.Version}}' >/dev/null 2>&1 || {
    echo "ERROR: the Docker daemon does not answer.  Start Docker Desktop first." >&2
    exit 1
}

# (no empty arrays: bash 3.2, the default on macOS, rejects them under set -u)
args=(--platform "$PLATFORM")
if [ "${1:-}" = "--force" ]; then
    args+=(--no-cache)
elif docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "image $IMAGE already exists (use --force to rebuild)"
    exit 0
fi
echo "building $IMAGE ($PLATFORM) ..."
docker build "${args[@]}" -t "$IMAGE" "$here"
echo "built $IMAGE -- now run: env/check.sh"
