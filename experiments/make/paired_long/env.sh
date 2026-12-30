# Source from the directory containing privpkg/ and experiments/.
export PYTHONPATH="$PWD:$PWD/experiments/make"
export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
export LONG_BATCH_DIR="${LONG_BATCH_DIR:-$PWD/runs/long-paired-v2}"
export LONG_CASE="${1:?select one of 1 to 6}"
export LONG_PILOT_OUTPUT="$LONG_BATCH_DIR/$(printf "long%02d" "$LONG_CASE")"
mkdir -p "$LONG_PILOT_OUTPUT"
