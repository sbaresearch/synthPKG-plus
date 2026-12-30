set -eu
. experiments/make/paired_long/env.sh "$1"
python3 -u -m paired_long.render
python3 -u -m paired_long.view LLM
