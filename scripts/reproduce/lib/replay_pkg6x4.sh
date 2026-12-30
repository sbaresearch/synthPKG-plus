#!/usr/bin/env bash
# Shared by daily_life_changes.sh and refinement.sh. Source it after common.sh.
# replay_pkg6x4: verify the shipped PKG-6x4 archives (SHA-256), unpack the frozen code and stored
# responses of PKG-6x4-reproduction.zip into $SRC and replay all 6 people x {Rule, LLM} offline
# (the replay fails on any cache miss), rebuilding runs/replay/results/*.csv. Needs ROOT, W, SRC, ZIP, step.
# REPRO_REUSE=1 reuses an existing replay in $SRC. Then compares the replayed graphs with the stored run.
replay_pkg6x4() {
  step "Verify shipped data (SHA-256)"
  (cd data && sha256sum --check --ignore-missing SHA256SUMS)
  # The inner archives (frozen code + stored responses) are listed in data/SHA256SUMS-inner, which was generated
  # from the v1.0 release assets because the release ships no inner manifest. No --ignore-missing: all must exist.
  (cd data && sha256sum --check SHA256SUMS-inner)
  if [ "${REPRO_REUSE:-}" = 1 ] && [ -f "$SRC/runs/replay/results/transitions.csv" ]; then
    step "Reusing the replay in $SRC (REPRO_REUSE=1)"
  else
    step "Unpack the frozen PKG-6x4 code and stored responses"
    rm -rf "$SRC"; mkdir -p "$SRC"
    "$PY" -I -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$ZIP" "$SRC"
    step "Offline replay of all 6 people x {Rule, LLM} from the stored responses, then rebuild the tables"
    (cd "$SRC" && PYTHONPATH="$SRC/synthpkg:$SRC/make-study" PYTHONHASHSEED=0 SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1 \
       "$PY" -m paired_long.pipeline --cache runs/pkg6-coordinated --out runs/replay --workers "$W" > replay.log 2>&1) \
       || { tail -20 "$SRC/replay.log" >&2; return 1; }
  fi
  step "Replayed graphs vs the shipped graphs"
  "$PY" -I "$_REPRO_DIR/lib/check_replay_graphs.py" "$SRC"
}
