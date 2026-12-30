# Shared helpers for scripts/reproduce/*.sh. Source it; do not execute it.
# REPRO_NAME (default: basename of the calling script) names the final PASS|FAIL|SKIP line.
# Exit codes: 0 PASS, 1 FAIL, 2 SKIP (never counted as PASS).

_REPRO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPRO_START=$SECONDS
REPRO_NAME="${REPRO_NAME:-$(basename "${0:-repro}" .sh)}"

repo_root() { (cd "$_REPRO_DIR/../.." && pwd); }

PY="${PY:-$(repo_root)/.venv/bin/python}"
[ -x "$PY" ] || PY="$(command -v python3)"
# A relative interpreter path (PY=.venv/bin/python) must survive the scripts' later `cd`.
case "$PY" in
  /*) ;;
  */*) PY="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")" ;;
esac

# skip <paper> <observed>: final SKIP line, exit 2.
skip() {
  echo "SKIP: $REPRO_NAME  (paper: $1; observed: $2)  [$((SECONDS - REPRO_START))s]"
  exit 2
}

unset_api_keys() {
  local v
  for v in $(env | sed -n 's/^\([A-Za-z0-9_]*API_KEY[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
  unset AZURE_OPENAI_ENDPOINT OPENAI_BASE_URL OPENAI_API_BASE ANTHROPIC_BASE_URL \
        ANTHROPIC_AUTH_TOKEN OPENAI_ORG_ID GOOGLE_APPLICATION_CREDENTIALS GEMINI_API_KEY
  for v in $(env | sed -n 's/^\([A-Za-z0-9_]*\(TOKEN\|SECRET\)[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
  export SYNTHPKG_NO_DOTENV=1  # privpkg.env.load_env must not re-inject keys from .env
}

require_data() {
  local root; root="$(repo_root)"
  if [ ! -d "$root/data/PKG-100" ]; then
    echo "Data missing: $root/data/PKG-100. Run: scripts/reproduce/download_data.sh" >&2
    exit 1
  fi
}

require_java() {
  if ! command -v java >/dev/null 2>&1; then
    echo "Java is required (HermiT reasoner) but was not found on PATH. Install a JRE 11+ and re-run." >&2
    skip "n/a" "Java not found"
  fi
}

# run_check <script>: compare results/reproduce/<script>.json with expected/<script>.json.
run_check() {
  local root; root="$(repo_root)"
  "$PY" "$_REPRO_DIR/check.py" --expected "$_REPRO_DIR/expected/$1.json" \
    --actual "$root/results/reproduce/$1.json" --name "$1" --elapsed "$((SECONDS - REPRO_START))"
}
