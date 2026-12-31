#!/usr/bin/env bash
# Generate the six PKG-6x4 portraits into portraits-raw/ (+ web-size assets/portraits/*.jpg), then rebuild docs/viewer.
# Usage: scripts/make_portraits.sh [--dry-run] [--force] [--yes] [--env-file PATH]
#   --env-file PATH  read KEY=VALUE lines (OPENAI_API_KEY) from PATH; values are never printed
#   --yes            skip the typed confirmation of the paid run
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# interpreter: $PY, else the repo venv, else the sibling checkout's venv, else python3
PY="${PY:-.venv/bin/python}"
[ -x "$PY" ] || PY="$ROOT/../synthPKG-plus/.venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
MODEL="gpt-image-2"; SIZE="1024x1024"; COUNT=6
DRY=0; YES=0; ENVF=""; PASS=()
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) sed -n "2,5p" "$0"; exit 0 ;;
    --dry-run) DRY=1; PASS+=("$1"); shift ;;
    --yes) YES=1; shift ;;
    --env-file) ENVF="${2:?--env-file needs a path}"; shift 2 ;;
    *) PASS+=("$1"); shift ;;
  esac
done
if [ -n "$ENVF" ]; then
  [ -f "$ENVF" ] || { echo "env file not found: $ENVF" >&2; exit 2; }
  set -a; . "$ENVF" >/dev/null 2>&1; set +a
fi
if [ "$DRY" = 0 ]; then
  [ -n "${OPENAI_API_KEY:-}" ] || { echo "OPENAI_API_KEY is not set (export it or use --env-file PATH)" >&2; exit 2; }
  echo "Paid run: $COUNT images, model $MODEL, size $SIZE."
  echo "Estimated cost: about \$0.05-0.20 per image, \$0.30-1.20 in total (approximate; the price is not recorded in the repo)."
  if [ "$YES" = 0 ]; then
    read -r -p 'Type "yes" to continue: ' ans
    [ "$ans" = "yes" ] || { echo "aborted"; exit 1; }
  fi
fi
"$PY" -m viewer.portraits "${PASS[@]}"
# the export needs data/PKG-6x4 (scripts/reproduce/download_data.sh)
if [ "$DRY" = 0 ]; then "$PY" -m viewer.export --dataset data/PKG-6x4 --out docs/viewer; fi
