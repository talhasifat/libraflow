#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
bash setup.sh
"${MONITOR_DOCKER:-docker}" compose up -d --wait
python3 -B publish-dashboard.py
