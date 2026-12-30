set -eu
. experiments/make/paired_long/env.sh "$1"
out="$LONG_PILOT_OUTPUT"
python3 -u experiments/make/longitudinal_run.py "$out/Rule" --config "${PKG_SCENARIOS:-experiments/make/config/longitudinal.yaml}" --cases "$1" --workers 1
python3 -u experiments/make/longitudinal_audit.py "$out/Rule" --cases "$1" --workers 1
python3 -u -m paired_long.view Rule
