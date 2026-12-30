#!/usr/bin/env bash
# Reproduce the ontology counts (Supplement S1): ontology counts (78/96/132/2, 2,321 triples, 21 unions), the SynthPKG v1.0 comparison,
# HermiT consistency (ROBOT 1.9.10), and the compatibility table: the eight unmodified
# SynthPKG v1.0 queries run per persona over the shipped PKG-100.nq.gz (identical to the
# frozen-generator regeneration, see competency_questions.sh), compared with references
# derived from private_truth and the raw records. Offline and $0 once the pinned downloads
# (ROBOT jar, v1.0 queries/ontology at commit 92b2e0fd, both SHA-256 verified) are cached in tools/.
# Needs data/ (download_data.sh), Java 11+, `pip install -r requirements.txt` (pyoxigraph).
# About 6 minutes; REPRO_REUSE=1 reuses the loaded data store in runs/reproduce/ontology-store.
# Usage: ontology.sh [--help]
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
require_data
require_java
step() { echo "== [$((SECONDS - REPRO_START))s] $*"; }

ROBOT_VERSION=1.9.10
ROBOT_SHA256=16a73c074f3df359a7338a84b4e0788785fe06117f931bb9796e9619ea776105
V1_COMMIT=92b2e0fd6d33e7ac63bcd33fde01d062477c14dc   # tag v1.0 of sbaresearch/synthPKG
ROBOT_JAR="$ROOT/tools/robot-$ROBOT_VERSION/robot.jar"
V1="$ROOT/tools/v1.0-${V1_COMMIT:0:8}"
V1_SUMS="$ROOT/scripts/reproduce/lib/v1.0-SHA256SUMS"

# Downloads first: nothing below may use the network.
step "Fetch pinned inputs (cached in tools/)"
if ! echo "$ROBOT_SHA256  $ROBOT_JAR" | sha256sum --check --status 2>/dev/null; then
  mkdir -p "$(dirname "$ROBOT_JAR")"
  curl -fL --retry 3 -o "$ROBOT_JAR" "https://github.com/ontodev/robot/releases/download/v$ROBOT_VERSION/robot.jar"
  echo "$ROBOT_SHA256  $ROBOT_JAR" | sha256sum --check --status || { echo "ROBOT jar SHA-256 mismatch" >&2; exit 1; }
fi
while read -r _ f; do
  if [ ! -f "$V1/$f" ]; then
    mkdir -p "$V1/$(dirname "$f")"
    curl -fL --retry 3 -o "$V1/$f" "https://raw.githubusercontent.com/sbaresearch/synthPKG/$V1_COMMIT/$f"
  fi
done < "$V1_SUMS"
(cd "$V1" && sha256sum --check --quiet "$V1_SUMS")
unset_api_keys

"$PY" -c 'import pyoxigraph' 2>/dev/null || { echo "pyoxigraph missing: pip install -r requirements.txt" >&2; exit 1; }

step "Verify shipped data (SHA-256)"
(cd data && sha256sum --check --ignore-missing SHA256SUMS)
(cd data/PKG-100 && sha256sum --check --ignore-missing SHA256SUMS)

step "HermiT via ROBOT $ROBOT_VERSION (scripts/run_ontology_checks_docker.sh with ROBOT_JAR)"
OUT=out/ontology-checks; mkdir -p "$OUT"
# ROBOT 1.9.10 URL-decodes its own jar path ('+' becomes a space), so it cannot start from a checkout
# whose path contains '+': run it from a private copy.
JARDIR="$(mktemp -d)"; trap 'rm -rf "$JARDIR"' EXIT; cp "$ROBOT_JAR" "$JARDIR/robot.jar"
ROBOT_JAR="$JARDIR/robot.jar" ONTOLOGY_CHECKS_OUT="$ROOT/$OUT" bash scripts/run_ontology_checks_docker.sh > "$ROOT/$OUT.log" 2>&1 \
  || { cat "$ROOT/$OUT.log" >&2; echo "ontology checks failed (see above)" >&2; }
[ -f "$OUT/summary.txt" ] || { echo "no ROBOT summary produced" >&2; exit 1; }

if [ "${REPRO_REUSE:-}" != 1 ]; then rm -rf runs/reproduce/ontology-store; fi
step "Load PKG-100, run the eight v1.0 queries per persona, collect"
mkdir -p results/reproduce
"$PY" scripts/reproduce/lib/ontology_collect.py --repo . --v1 "$V1" --nq data/PKG-100/PKG-100.nq.gz \
  --store runs/reproduce/ontology-store --hermit "$OUT/summary.txt" --out results/reproduce/ontology.json > /dev/null

run_check ontology
