#!/usr/bin/env bash
# Reproduce 'Computational requirements': model requests, tokens and USD (1,117 / 2,277,522 / 351,783 / 10.53; +47 sensitivity
# -> 1,164 / 11.26), per-stage requests and costs, prices, and the PKG-100 run record values.
# Everything is recomputed from STORED provider responses (assessment/responses.zip and the frozen
# PKG-6x4 run) by the offline replay; no model API is called. Timings (API minutes, wall clock) are
# printed and stored but never judged PASS/FAIL. Needs data/ (download_data.sh). About 1 minute.
# Usage: costs.sh [--help]
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
require_data
unset_api_keys
step() { echo "== [$((SECONDS - REPRO_START))s] $*"; }


REPLAY=runs/reproduce/costs-replay
rm -rf "$REPLAY"; mkdir -p runs/reproduce results/reproduce
step "Replay stored responses offline (replay.py checks that all six tables equal the release)"
SYNTHPKG_NO_DOTENV=1 PATH="$(dirname "$PY"):$PATH" bash experiments/make/run-study.sh --assess --out "$REPLAY" \
  > runs/reproduce/costs-replay.log 2>&1 || { tail -20 runs/reproduce/costs-replay.log >&2; exit 1; }
tail -1 runs/reproduce/costs-replay.log

step "Collect costs and run records"
"$PY" scripts/reproduce/lib/costs_collect.py --make experiments/make --replay "$REPLAY" --out results/reproduce/costs.json
"$PY" -c 'import json; t=json.load(open("results/reproduce/costs.json"))["timings"]
print("TIMINGS (reported only): " + ", ".join(f"{k}={v:.1f}" for k, v in t.items() if not isinstance(v, dict)))'
run_check costs
