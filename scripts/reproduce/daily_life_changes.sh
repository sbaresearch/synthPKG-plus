#!/usr/bin/env bash
# Reproduce 'Changes in daily life across three years': changes in daily life across three years (PKG-6x4: 6 people, rule-based vs
# LLM-assisted planning), the longitudinal without->with table, the 24 comparisons, the
# scenario configuration, and the four-year temporal regression tests (216 expected changes,
# 7,659 unaffected comparisons). Offline ($0, no API call, never --live): the LLM-assisted
# histories are rebuilt from the STORED GPT-5.4 mini responses shipped in
# PKG-6x4-reproduction.zip (the replay fails on any cache miss), using the frozen code in
# that zip; the regression tests run the repository generator (rule-based, no model).
# Needs data/ (download_data.sh). About 8 minutes with 6 workers, ~1 GB scratch in runs/.
# Usage: daily_life_changes.sh [--help]   (REPRO_WORKERS=N, REPRO_REUSE=1 reuses runs/reproduce)
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,11p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
require_data
unset_api_keys  # no key may reach the drivers; replay is offline and fails on a cache miss
W="${REPRO_WORKERS:-6}"; WORK=runs/reproduce
SRC="$ROOT/$WORK/p6x4"   # unpacked PKG-6x4-reproduction.zip: frozen code, config and stored responses
ZIP=data/PKG-6x4/PKG-6x4-reproduction.zip
step() { echo "== [$((SECONDS - REPRO_START))s] $*"; }

source "$_REPRO_DIR/lib/replay_pkg6x4.sh"
replay_pkg6x4

if [ "${REPRO_REUSE:-}" = 1 ] && [ -f "$WORK/life-changes/totals.json" ]; then
  step "Reusing $WORK/life-changes"
else
  step "Four-year temporal regression tests (life_changes.py, repository generator)"
  rm -rf "$WORK/life-changes"
  PYTHONPATH="$ROOT:$ROOT/experiments/make:$ROOT/synthpkg" PYTHONHASHSEED=0 SYNTHPKG_NO_DOTENV=1 \
    "$PY" experiments/make/life_changes.py "$WORK/life-changes" > /dev/null
fi

step "Collect observed values"
mkdir -p results/reproduce
"$PY" -I scripts/reproduce/lib/daily_life_collect.py --replay "$SRC/runs/replay" \
  --config "$SRC/make-study/config/longitudinal.yaml" --life "$WORK/life-changes" \
  --out results/reproduce/daily_life_changes.json

run_check daily_life_changes
