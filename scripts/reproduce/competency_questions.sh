#!/usr/bin/env bash
# Reproduce 'Competency question coverage and semantic consistency' and Supplement S1: PKG-100 competency-question coverage, SHACL, the pair and
# draw counts, the PKG-100 settings, and the four-person CQ test scenario with its
# perturbations. Rule-based and offline ($0): the PKG-100 pipeline is re-run from the
# frozen generator inside PKG-100-reproduction.zip (the repository generator has moved
# on and gives other histories), `study.py cq` from the repository, and every number
# is recomputed from their output.
# Needs data/ (download_data.sh). About 20 minutes with 8 workers, ~3 GB scratch in runs/.
# Usage: competency_questions.sh [--help]   (REPRO_WORKERS=N, REPRO_REUSE=1 reuses runs/reproduce)
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
case "${1:-}" in -h|--help) sed -n '2,8p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac

ROOT="$(repo_root)"; cd "$ROOT"
require_data
unset_api_keys  # no key may reach the drivers; none of them needs Java or a network
SRC="$ROOT/runs/reproduce/src"   # frozen code of the PKG-100 release: make-study/ and synthpkg/
export PYTHONPATH="$SRC/synthpkg:$SRC/make-study:$ROOT:$ROOT/experiments/make" PYTHONHASHSEED=0 SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
unset PYTHONOPTIMIZE
W="${REPRO_WORKERS:-8}"; M="$SRC/make-study"; WORK=runs/reproduce
ZIP=data/PKG-100/PKG-100-reproduction.zip
step() { echo "== [$((SECONDS - REPRO_START))s] $*"; }

step "Verify shipped data (SHA-256)"
(cd data && sha256sum --check --ignore-missing SHA256SUMS)
(cd data/PKG-100 && sha256sum --check --ignore-missing SHA256SUMS)

step "Unpack the frozen PKG-100 code"
rm -rf "$SRC"; mkdir -p "$SRC"
"$PY" -I -c 'import sys, zipfile; z = zipfile.ZipFile(sys.argv[1]); [z.extract(n, sys.argv[2]) for n in z.namelist() if n.startswith(("make-study/", "synthpkg/"))]' "$ZIP" "$SRC"

pipeline() {  # pipeline <generator> <dir> <steps...>: generate, link, views, cq (+check, merge for the main run)
  local gen="$1" dir="$2"
  "$PY" "$gen" "$dir/base" --config "$M/config/pkg-100.yaml" --workers "$W" > /dev/null
  cp -R "$dir/base" "$dir/social"
  "$PY" "$M/cohort_link.py" "$dir/social" --policy "$SRC/synthpkg/privpkg/config/social_temporal.yaml" > /dev/null
  "$PY" "$M/cohort_views.py" "$dir/social" > /dev/null
}

if [ "${REPRO_REUSE:-}" = 1 ] && [ -f "$WORK/pkg100/.done" ]; then
  step "Reusing $WORK/pkg100 (REPRO_REUSE=1)"
else
  rm -rf "$WORK/pkg100"; mkdir -p "$WORK/pkg100"
  step "PKG-100: generate, link, views"
  pipeline "$M/cohort_generate.py" "$WORK/pkg100"
  step "PKG-100: link the base policy (audit input)"
  "$PY" "$M/cohort_link.py" "$WORK/pkg100/base" > /dev/null
  step "PKG-100: SHACL on the 100 observed views"
  "$PY" "$M/cohort_check.py" "$WORK/pkg100/social" --workers "$W" > /dev/null
  step "PKG-100: CQ1-CQ12 coverage"
  "$PY" "$M/cohort_cq.py" "$WORK/pkg100/social" --workers "$W" > /dev/null
  step "PKG-100: merge into one RDF dataset"
  "$PY" "$M/cohort_merge.py" "$WORK/pkg100/social" "$WORK/pkg100/social.nq.gz" > /dev/null
  step "PKG-100: shared-meeting audit and pair counts"
  "$PY" "$M/cohort_social_audit.py" "$WORK/pkg100/base" "$WORK/pkg100/social" > /dev/null
  "$PY" "$M/cohort_pair_counts.py" "$WORK/pkg100/social" > "$WORK/pkg100/social/pair-counts.json"
  touch "$WORK/pkg100/.done"
fi
"$PY" scripts/reproduce/lib/compare_reference.py "$WORK/pkg100" "$ZIP"

if [ "${REPRO_REUSE:-}" = 1 ] && [ -f "$WORK/initial/.done" ]; then
  step "Reusing $WORK/initial"
else
  rm -rf "$WORK/initial"; mkdir -p "$WORK/initial"
  step "Initial release (no record catalogue): generate, link, views, CQ"
  pipeline scripts/reproduce/lib/generate_initial.py "$WORK/initial"
  "$PY" "$M/cohort_cq.py" "$WORK/initial/social" --workers "$W" > /dev/null
  touch "$WORK/initial/.done"
fi

step "Four-person CQ scenario (study.py cq)"
rm -rf "$WORK/cq"
"$PY" "$ROOT/experiments/make/study.py" cq "$WORK/cq" > /dev/null

step "Collect observed values"
mkdir -p results/reproduce
"$PY" scripts/reproduce/lib/competency_collect.py --repo . --src "$SRC" --run "$WORK/pkg100" --cq "$WORK/cq" \
  --initial "$WORK/initial/social" --traces data/PKG-100/evidence/pkg100-release-traces.json --out results/reproduce/competency_questions.json

run_check competency_questions
