#!/usr/bin/env bash
# Run every reproduction script in order and print one summary table (about 50 minutes clean, $0, offline).
# Needs data/ (download_data.sh runs first if it is missing) and Java 11+ for ontology.sh.
# Keeps going after a failure. REPRO_REUSE=1 is passed through to the scripts.
# Ends with ALL PASS (exit 0), PASS WITH SKIPS (exit 2) or SOME FAILED (exit 1).
# Usage: all.sh [--help]
set -uo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,6p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
D="$ROOT/scripts/reproduce"
[ -d data/PKG-100 ] || bash "$D/download_data.sh" || { echo "data download failed" >&2; exit 1; }
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
FILES=()
for s in competency_questions daily_life_changes refinement ontology controlled calendar_comparison scheduling travel costs; do
  echo "######## $s"
  REPRO_NAME="$s" bash "$D/$s.sh" 2>&1 | tee "$TMP/$s.txt" | tail -n 3
  FILES+=("$TMP/$s.txt")
done
echo
"$PY" "$D/lib/all_summary.py" "${FILES[@]}"
