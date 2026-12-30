#!/usr/bin/env bash
# Reproduce the scheduling experiment (Supplement S3): scheduling with and without shared constraints (blocking). Six candidate profiles
# (POOL in journal/planning.py), the two most different are selected (DE frequent traveller, FR student),
# profile seed 771, 10 seeds each, S (shared constraints) vs no_blocks, 12 months: 40 rule-generated
# histories. Counts histories with a local meeting during a trip, conflicting pairs, eligible pairs.
# Offline ($0, no model call, never --live; keys are unset). Rebuilds all 40 histories with
# experiments/make/study.py (schedule, analyse) in runs/reproduce/schedule. About 1 minute.
# Usage: scheduling.sh [--help]   (REPRO_REUSE=1 reuses runs/reproduce/schedule)
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,8p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
require_data
unset_api_keys
step() { echo "== [$((SECONDS - REPRO_START))s] $*"; }
export SYNTHPKG_ALLOW_NO_OSM=1 SYNTHPKG_STRICT_OFFLINE=1 PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
RUN=runs/reproduce/schedule

if [ "${REPRO_REUSE:-}" != 1 ]; then rm -rf "$RUN"; fi
if [ ! -f "$RUN/measurements.csv" ]; then
  step "Generate 2 profiles x 10 seeds x {S, no_blocks} x 12 months"
  "$PY" experiments/make/study.py schedule "$RUN" > runs/reproduce/schedule.log 2>&1 \
    || { tail -20 runs/reproduce/schedule.log >&2; exit 1; }
fi
step "Analyse"
"$PY" experiments/make/study.py analyse "$RUN" > /dev/null
mkdir -p results/reproduce
"$PY" scripts/reproduce/lib/scheduling_collect.py --run "$RUN" --out results/reproduce/scheduling.json
run_check scheduling
