#!/usr/bin/env bash
# Repository-root entry point for the PKG-6x4 study scripts, e.g.
#   bash run-study.sh --assess --out runs/recheck
# It downloads and verifies the data first if needed (offline: the zips are in datasets/),
# then calls experiments/make/run-study.sh with the same arguments.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ ! -e "$ROOT/experiments/make/results/pkg6x4/assessment/responses.zip" ]; then
  bash "$ROOT/scripts/reproduce/download_data.sh"
fi
exec bash "$ROOT/experiments/make/run-study.sh" "$@"
