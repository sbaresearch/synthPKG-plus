#!/usr/bin/env bash
# Verify the dataset zips in datasets/ against data/SHA256SUMS, unpack into data/
# and link the large frozen files into experiments/make/results/ where the frozen
# drivers (replay.py, paired100, human_review) expect them.
# Default source: the repo's datasets/ folder (no network). Usage: download_data.sh [--from DIR|URL]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DATA="${SYNTHPKG_DATA_DIR:-$ROOT/data}"
SUMS="${SYNTHPKG_SUMS:-$ROOT/data/SHA256SUMS}"
LINKROOT="${SYNTHPKG_LINK_ROOT:-$ROOT}"
SRC="${SYNTHPKG_DATASETS:-$ROOT/datasets}"
ASSETS=(PKG-100.zip PKG-6x4.zip)
# data path -> in-repo path, relative to experiments/make/results
LINKS=(
  "PKG-100/PKG-100.nq.gz:pkg-100-social/PKG-100.nq.gz"
  "PKG-100/PKG-100-reproduction.zip:pkg-100-social/PKG-100-reproduction.zip"
  "PKG-6x4/PKG-6x4-reproduction.zip:pkg6x4/PKG-6x4-reproduction.zip"
  "PKG-6x4/PKG-6x4-coordinated.zip:pkg6x4/PKG-6x4-coordinated.zip"
  "PKG-6x4/assessment/responses.zip:pkg6x4/assessment/responses.zip"
)

while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) sed -n '2,/^set -e/p' "${BASH_SOURCE[0]}" | grep '^#' | sed 's/^# \{0,1\}//'; exit 0 ;;
    --from) SRC="${2:?--from needs DIR or URL}"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ -f "$SUMS" ] || { echo "missing checksum list: $SUMS" >&2; exit 2; }

mkdir -p "$DATA"
for a in "${ASSETS[@]}"; do
  if [[ "$SRC" == http://* || "$SRC" == https://* ]]; then
    curl -fL --retry 3 -o "$DATA/$a" "${SRC%/}/$a" || { echo "download failed: $a" >&2; exit 1; }
  else
    [ -f "$SRC/$a" ] || { echo "missing asset: $SRC/$a" >&2; exit 1; }
    cp "$SRC/$a" "$DATA/$a"
  fi
  want="$(awk -v n="$a" '$2==n {print $1}' "$SUMS")"
  [ -n "$want" ] || { echo "$a: not listed in $SUMS" >&2; exit 1; }
  got="$(sha256sum "$DATA/$a" | cut -d' ' -f1)"
  if [ "$got" != "$want" ]; then
    echo "CHECKSUM MISMATCH: $a (expected $want, got $got)" >&2
    rm -f "$DATA/$a"
    exit 1
  fi
  echo "verified $a"
done

for a in "${ASSETS[@]}"; do
  python3 -I -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$DATA/$a" "$DATA"
done

for pair in "${LINKS[@]}"; do
  from="$DATA/${pair%%:*}"
  to="$LINKROOT/experiments/make/results/${pair##*:}"
  mkdir -p "$(dirname "$to")"
  ln -sfn "$from" "$to"
done
echo "data ready in $DATA"
