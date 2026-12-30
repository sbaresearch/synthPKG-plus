#!/usr/bin/env bash
# Reproduce the controlled experiments of the supplement (Supplement S2). Offline ($0, no LLM, keys unset, never --live):
#  1. domain coverage: privpkg.domain_check generates the three profiles (student, parent, retiree; Austria,
#     seed 42, two days of sensors, no LLM) and reports declared / observed domains and SHACL on the observed graphs;
#  2. history and verification ("Mara Kern"): cases/employment/reproduce.py rebuilds the three RDF versions,
#     runs the six queries and the SHACL controls, and asserts its own answers against expected.json;
#  3. hidden wrong links: cases/links/check.py enumerates all n! assignments for n = 2..6 (1,744 mappings).
# The three case outputs are also compared with the saved results.json files shipped in the repo.
# Usage: controlled.sh [--help]   (about 20 s; REPRO_REUSE=1 reuses runs/reproduce/e8)
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
require_data
unset_api_keys
WORK=runs/reproduce/e8; CASES=experiments/make/cases
step() { echo "== [$((SECONDS - REPRO_START))s] $*"; }
export PYTHONPATH="$ROOT" SYNTHPKG_ALLOW_NO_OSM=1 SYNTHPKG_STRICT_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1

if [ "${REPRO_REUSE:-}" = 1 ] && [ -f "$WORK/domains.json" ] && [ -f "$WORK/cases/links/links.json" ]; then
  step "Reusing $WORK (REPRO_REUSE=1)"
else
  rm -rf "$WORK"; mkdir -p "$WORK"
  step "Domain coverage: three profiles, seed 42"
  "$PY" -W ignore -m privpkg.domain_check --out "$WORK/domains.json" > "$WORK/domains.log" 2>&1 \
    || { tail -20 "$WORK/domains.log" >&2; exit 1; }
  cp -r "$CASES" "$WORK/cases"   # run in a scratch copy; the shipped results.json files stay untouched
  step "Employment case (Mara Kern)"
  (cd "$WORK/cases/employment" && "$PY" -B reproduce.py > ../employment.log 2>&1) \
    || { tail -20 "$WORK/cases/employment.log" >&2; exit 1; }
  step "Hidden wrong-link enumeration n = 2..6"
  (cd "$WORK/cases/links" && "$PY" check.py > links.json 2> ../links.log) \
    || { tail -20 "$WORK/cases/links.log" >&2; exit 1; }
fi
cmp -s "$WORK/cases/employment/results.json" "$CASES/employment/results.json" \
  || { echo "employment results differ from the shipped results.json" >&2; exit 1; }
cmp -s "$WORK/cases/links/links.json" "$CASES/links/results.json" \
  || { echo "links results differ from the shipped results.json" >&2; exit 1; }

step "Collect observed values"
mkdir -p results/reproduce
"$PY" -I scripts/reproduce/lib/controlled_collect.py --domains "$WORK/domains.json" \
  --employment "$WORK/cases/employment" --links "$WORK/cases/links" --out results/reproduce/controlled.json
run_check controlled
