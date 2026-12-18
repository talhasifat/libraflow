#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
"${MONITOR_DOCKER:-docker}" compose down
