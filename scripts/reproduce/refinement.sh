#!/usr/bin/env bash
# Reproduce 'Effects of LLM-guided refinement': LLM-guided refinement on PKG-6x4 (24 files: 6 people x {Rule, LLM} x before/after refinement):
# the behavioural preference table (Revised / Original / No preference by revision type and planning method),
# message, meeting and activity counts, the consistency checks (SHACL, overlaps, links preserved), the retailer
# sensitivity and the per-person revisions table. Offline ($0, no API call, never --live; keys are unset):
#  1. the refinement histories are rebuilt from the STORED GPT-5.4 mini / Claude Opus 5.6 responses in
#     PKG-6x4-reproduction.zip (frozen code in that zip; a cache miss fails the replay), and
#  2. the independent behavioural assessment (GPT-6.3 Astra) is replayed from assessment/responses.zip with
#     experiments/make/results/pkg6x4/assessment/replay.py, which also checks "All six tables match the release".
# Needs data/ (download_data.sh). About 9 minutes with 6 workers, ~3 GB scratch in runs/.
# Usage: refinement.sh [--help]   (REPRO_WORKERS=N, REPRO_REUSE=1 reuses runs/reproduce)
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
require_data
unset_api_keys  # no key may reach the drivers; replays are offline and fail on a cache miss
W="${REPRO_WORKERS:-6}"; WORK=runs/reproduce
SRC="$ROOT/$WORK/p6x4"   # unpacked PKG-6x4-reproduction.zip: frozen code, config and stored responses
ZIP=data/PKG-6x4/PKG-6x4-reproduction.zip
step() { echo "== [$((SECONDS - REPRO_START))s] $*"; }

source "$_REPRO_DIR/lib/replay_pkg6x4.sh"
replay_pkg6x4

ASSESS="$WORK/assess-replay"
if [ "${REPRO_REUSE:-}" = 1 ] && [ -f "$ASSESS/assessment/comparisons.csv" ]; then
  step "Reusing $ASSESS (REPRO_REUSE=1)"
else
  step "Replay the independent assessment from the stored responses (Astra, Opus)"
  rm -rf "$ASSESS"
  SYNTHPKG_NO_DOTENV=1 "$PY" experiments/make/results/pkg6x4/assessment/replay.py --out "$ASSESS" > "$WORK/assess.log" 2>&1 \
    || { tail -20 "$WORK/assess.log" >&2; exit 1; }
  tail -1 "$WORK/assess.log"   # "All six tables match the release."
fi

step "Collect observed values"
mkdir -p results/reproduce
"$PY" -I scripts/reproduce/lib/refinement_collect.py --replay "$SRC/runs/replay" --assess "$ASSESS" \
  --coordinated data/PKG-6x4/PKG-6x4-coordinated.zip --out results/reproduce/refinement.json

run_check refinement
