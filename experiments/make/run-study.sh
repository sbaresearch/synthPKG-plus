#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONPATH="$PWD:$PWD/experiments/make"
export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
unset PYTHONOPTIMIZE
if [[ -x .venv/bin/python3 ]]; then export PATH="$PWD/.venv/bin:$PATH"; fi
case "${1:-}" in
  --assess)
    shift
    exec python3 experiments/make/results/pkg6x4/assessment/replay.py "$@";;
  --verify)
    shift
    exec python3 -m paired_long.pipeline.report "${1:-runs/pkg6-coordinated}";;
  --tests)
    exec python3 -m pytest -q experiments/make/paired_long/pipeline/test_reassess.py experiments/make/paired_long/pipeline/test_pipeline.py experiments/make/paired_long/full/test_full.py experiments/make/paired_long/call_comparison/test_calls.py experiments/make/paired_long/expanded/test_expanded.py experiments/make/test_paired_long.py experiments/make/test_longitudinal_config.py;;
  --help|-h)
    echo 'bash experiments/make/run-study.sh [--verify [RUN] | --assess --out NEW_DIRECTORY | --tests | other pipeline options]'
    exec python3 -m paired_long.pipeline --help;;
esac
exec python3 -m paired_long.pipeline --cache runs/pkg6-coordinated --out runs/replay "$@"
