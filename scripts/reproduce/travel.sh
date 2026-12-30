#!/usr/bin/env bash
# Reproduce the travel duration and destination analysis (Supplement S6): conditional travel durations, 120 personas x AT/DE/FR in 2025, rule-based generator
# (survey vs original vs shuffled vs simpler rule vs adjusted; multipliers 0.716484 / 1.045554;
# seeded 10,000-draw bootstrap and permutation; share abroad). Offline, $0.
# The 720 saved graphs are not shipped and cannot be regenerated: frozen_travel.py requires the exact
# 2026-12-26 generator sources (16 of 130 hashes differ and are not in v4-sources.json.gz). The paired
# per-trip extracts that the analysis consumes ARE shipped (SHA-256 verified below); every statistic,
# interval, share and count is recomputed from them by conditional_analysis.py / conditional_sensitivity.py.
# Needs data/ (download_data.sh). About 15 seconds.
# Usage: travel.sh [--help]
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
require_data
unset_api_keys
step() { echo "== [$((SECONDS - REPRO_START))s] $*"; }

SRC=experiments/make/results/conditional-travel
WORK=runs/reproduce/travel
export PYTHONPATH="$ROOT:$ROOT/experiments/make" SYNTHPKG_ALLOW_NO_OSM=1 SYNTHPKG_STRICT_OFFLINE=1

step "Verify the shipped paired extracts (SHA-256)"
(cd "$SRC" && sha256sum --check --quiet "$ROOT/scripts/reproduce/lib/travel-inputs-SHA256SUMS")

step "Frozen-source manifest (informational: graph regeneration needs it)"
if "$PY" experiments/make/frozen_travel.py "$SRC" > runs/reproduce-frozen.log 2>&1; then
  echo "manifest verified"
else
  echo "manifest NOT verifiable: current generator sources differ from the 2026-12-26 freeze; graphs not regenerated"
fi
rm -f runs/reproduce-frozen.log

step "Recompute every statistic from the extracts (derived files removed first)"
rm -rf "$WORK"; mkdir -p runs/reproduce results/reproduce
cp -R "$SRC" "$WORK"
rm -f "$WORK"/{comparison.csv,diagnostics.json,sensitivity.json,paired-trips.csv,references.json,graph-audit.json}
"$PY" experiments/make/conditional_analysis.py "$WORK" > "$WORK.log" 2>&1 || { tail -20 "$WORK.log" >&2; exit 1; }
"$PY" experiments/make/conditional_sensitivity.py "$WORK" >> "$WORK.log" 2>&1 || { tail -20 "$WORK.log" >&2; exit 1; }

step "Collect"
"$PY" scripts/reproduce/lib/travel_collect.py --work "$WORK" --repo . --out results/reproduce/travel.json
run_check travel
