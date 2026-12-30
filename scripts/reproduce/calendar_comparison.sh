#!/usr/bin/env bash
# Reproduce the calendar comparison (Supplement S2): SynthPKG+ vs P-ContextBench calendars. Three public P-ContextBench histories (free download,
# pinned revision ccc77a1, SHA-256 verified against experiments/make/external/inputs.json) vs three
# rule-generated SynthPKG histories paired by age/sex, 1-28 March 2026: entries, SHACL violations, entries
# without end time, overlaps, injected 5-minute overlap controls, and the message-date match of the
# calendar-message link query. Offline after the download ($0, no model call; keys are unset).
# Needs network once for the three files (cached in tools/); without network and cache it SKIPs (exit 2).
# About 3 minutes; REPRO_REUSE=1 reuses the generated SynthPKG histories in runs/reproduce/calendar/data.
# Usage: calendar_comparison.sh [--help]
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
require_data
step() { echo "== [$((SECONDS - REPRO_START))s] $*"; }
INPUTS=experiments/make/external/inputs.json
PCB="$ROOT/tools/p-contextbench"; SUMS="$(mktemp)"; trap 'rm -f "$SUMS"' EXIT

# Download first: nothing after unset_api_keys may use the network.
step "Fetch the pinned P-ContextBench files (cached in tools/)"
REV="$("$PY" -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["revision"])' "$INPUTS")"
"$PY" -I -c 'import json,sys; [print(h, f) for f, h in json.load(open(sys.argv[1]))["files"].items()]' "$INPUTS" > "$SUMS"
mkdir -p "$PCB"
while read -r h f; do
  echo "$h  $PCB/$f" | sha256sum --check --status 2>/dev/null && continue
  mkdir -p "$PCB/$(dirname "$f")"
  curl -fsSL --retry 2 --max-time 120 -o "$PCB/$f" "https://raw.githubusercontent.com/TruePersona/P-ContextBench/$REV/$f" 2>/dev/null \
    || skip "P-ContextBench $REV" "download unavailable (no network and no cached copy in tools/p-contextbench)"
  echo "$h  $PCB/$f" | sha256sum --check --status || { echo "SHA-256 mismatch: $f" >&2; exit 1; }
done < "$SUMS"
unset_api_keys
export SYNTHPKG_ALLOW_NO_OSM=1 SYNTHPKG_STRICT_OFFLINE=1 PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1

step "Generate S1-S3, run the external comparison, controls and link query"
mkdir -p results/reproduce runs/reproduce/calendar
REUSE=(); [ "${REPRO_REUSE:-}" = 1 ] && REUSE=(--reuse)
"$PY" scripts/reproduce/lib/calendar_collect.py --pcontext "$PCB" --work runs/reproduce/calendar \
  --out results/reproduce/calendar_comparison.json "${REUSE[@]}" > runs/reproduce/calendar.log 2>&1 \
  || { tail -25 runs/reproduce/calendar.log >&2; exit 1; }
grep "^Note:" runs/reproduce/calendar.log
run_check calendar_comparison
