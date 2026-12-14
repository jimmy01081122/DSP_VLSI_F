#!/usr/bin/env bash
# Verify the environment: tool versions against env/versions.lock and one
# small job per tool.  Run this once after env/build.sh.
#   env/check.sh            compare with env/versions.lock
#   env/check.sh --update   rewrite env/versions.lock (after changing the image)
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$here/run.sh" python3 env/check_env.py "$@"
