"""Tests for the reproduction checker, expected-file generator and common.sh."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
REPRO = REPO / "scripts" / "reproduce"
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPRO))

import check  # noqa: E402
import make_expected  # noqa: E402


def run_check(tmp_path, expected, actual, cwd=None):
    e, a = tmp_path / "e.json", tmp_path / "a.json"
    e.write_text(json.dumps(expected))
    a.write_text(json.dumps(actual))
    return subprocess.run(
        [sys.executable, str(REPRO / "check.py"), "--expected", str(e), "--actual", str(a), "--name", "t"],
        capture_output=True, text=True, cwd=cwd or tmp_path)


def exp(value, precision="x"):
    return {"value": value, "precision": precision, "text": "t"}


def test_round_to_paper_precision(tmp_path):
    assert check.compare("0.654", 0.6544)
    assert not check.compare("0.654", 0.6556)
    r = run_check(tmp_path, {"A-1": exp("0.654")}, {"A-1": 0.6544})
    assert r.returncode == 0 and "PASS A-1 paper=0.654 got=0.6544" in r.stdout
    r = run_check(tmp_path, {"A-1": exp("0.654")}, {"A-1": 0.6556})
    assert r.returncode == 1 and "FAIL A-1" in r.stdout


@pytest.mark.parametrize("paper,got,ok", [
    ("1,117", 1117, True), ("1,117", "1,117", True), ("1,117", 1118, False),
    ("441,503", "441503", True),
    ("13", 13.0, True), ("13", 14, False),
    ("0.716484", 0.7164841, True), ("0.716484", 0.716485, False),
    ("-0.74", -0.741, True),
    ("17.5%", "17.5%", True), ("17.5%", "17.4%", False),
    ("82/82", "82/82", True), ("82/82", "81/82", False),
    ("all", "all", True), ("all", "none", False),
    ("consistent", "consistent", True),
    ("September 2024", "September 2024", True), ("September 2024", "October 2024", False),
    ("120-240", "120-240", True),
    ("27.0.1", "27.0.1", True), ("27.0.1", "27.0.2", False),
    ("No", "no", False),
])
def test_value_kinds(paper, got, ok):
    assert check.compare(paper, got) is ok


def test_missing_claim_fails(tmp_path):
    r = run_check(tmp_path, {"A-1": exp("1"), "A-2": exp("2")}, {"A-1": 1})
    assert r.returncode == 1
    assert "FAIL A-2 paper=2 got=<missing>" in r.stdout
    assert "1/2 PASS" in r.stdout
    assert r.stdout.strip().splitlines()[-1].startswith("FAIL: t  (paper: 2 claims; observed: 1/2 PASS)")


def test_pass_final_line_and_nested_actual(tmp_path):
    r = run_check(tmp_path, {"A-1": exp("1")}, {"A-1": {"value": 1}})
    assert r.returncode == 0
    assert "1/1 PASS" in r.stdout
    last = r.stdout.strip().splitlines()[-1]
    assert last.startswith("PASS: t  (paper: 1 claims; observed: 1/1 PASS)  [") and last.endswith("s]")


def test_cwd_independent(tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()
    a = run_check(tmp_path, {"A-1": exp("1")}, {"A-1": 1}, cwd=other)
    b = run_check(tmp_path, {"A-1": exp("1")}, {"A-1": 1}, cwd=REPO)
    assert a.returncode == b.returncode == 0
    r = subprocess.run(["bash", "-c", f'cd /; source "{REPRO}/common.sh"; repo_root'],
                       capture_output=True, text=True)
    assert r.stdout.strip() == str(REPO)


def test_require_java_message(tmp_path):
    empty = tmp_path / "bin"
    empty.mkdir()
    for tool in ("dirname", "basename"):
        (empty / tool).symlink_to(subprocess.run(["which", tool], capture_output=True, text=True).stdout.strip())
    env = {"PATH": str(empty), "HOME": str(tmp_path), "REPRO_NAME": "ontology"}
    r = subprocess.run(["/bin/bash", "-c", f'source "{REPRO}/common.sh"; require_java; echo unreachable'],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 2
    assert "Java" in r.stdout + r.stderr and "unreachable" not in r.stdout
    assert r.stdout.strip().splitlines()[-1].startswith("SKIP: ontology  (paper: n/a; observed: Java not found")


def test_unset_api_keys():
    env = dict(os.environ, OPENAI_API_KEY="x", ANTHROPIC_API_KEY="y", AZURE_API_KEY="z")
    r = subprocess.run(["bash", "-c", f'source "{REPRO}/common.sh"; unset_api_keys; env | grep -c _API_KEY'],
                       capture_output=True, text=True, env=env)
    assert r.stdout.strip() == "0"


def test_make_expected_scopes_claims(tmp_path):
    claims = [
        {"id": "E3-001", "experiment": "E3", "value": "0.654", "precision": "3 d.p.", "text": "a", "status": "mapped"},
        {"id": "E3-002", "experiment": "E3", "value": "5", "precision": "integer", "text": "b", "status": "unmapped", "reproduce_class": "a"},
        {"id": "E3-003", "experiment": "E3", "value": "7", "precision": "integer", "text": "c", "status": "unmapped", "reproduce_class": "c"},
        {"id": "E3-004", "experiment": "E3", "value": "9", "precision": "integer", "text": "d", "status": "timing"},
        {"id": "E12-001", "experiment": "E12", "value": "9", "precision": "integer", "text": "e", "status": "out_of_scope"},
        {"id": "E4-001", "experiment": "E4", "value": "1", "precision": "integer", "text": "f", "status": "suspect", "reproduce_class": "b"},
    ]
    src = tmp_path / "claims.json"
    src.write_text(json.dumps(claims))
    out = tmp_path / "expected"
    counts = make_expected.generate(src, out)
    assert counts == {"refinement": 2, "costs": 1}
    assert json.loads((out / "refinement.json").read_text()) == {
        "E3-001": {"value": "0.654", "precision": "3 d.p.", "text": "a"},
        "E3-002": {"value": "5", "precision": "integer", "text": "b"}}
    skipped = json.loads((out / "_not_checked.json").read_text())
    assert {s["id"]: s["reason"] for s in skipped} == {
        "E3-003": "class c", "E3-004": "timing (reported only)", "E12-001": "out_of_scope"}


def test_make_expected_unknown_experiment_fails(tmp_path):
    src = tmp_path / "c.json"
    src.write_text(json.dumps([{"id": "E99-1", "experiment": "E99", "value": "1", "precision": "i", "text": "", "status": "mapped"}]))
    with pytest.raises(ValueError, match="E99"):
        make_expected.generate(src, tmp_path / "o")


def test_committed_expected_matches_matrix():
    counts = make_expected.generate(REPO / "docs" / "paper-claims.json", None)
    for script, n in counts.items():
        assert len(json.loads((REPRO / "expected" / f"{script}.json").read_text())) == n


def test_empty_expected_fails(tmp_path):
    r = run_check(tmp_path, {}, {})
    assert r.returncode == 1
    assert r.stdout.strip().splitlines()[-1].startswith("FAIL: t")


def test_missing_actual_file_fails_cleanly(tmp_path):
    e = tmp_path / "e.json"
    e.write_text(json.dumps({"A-1": exp("1")}))
    r = subprocess.run([sys.executable, str(REPRO / "check.py"), "--expected", str(e),
                        "--actual", str(tmp_path / "nope.json"), "--name", "t"],
                       capture_output=True, text=True)
    assert r.returncode == 1 and "Traceback" not in r.stderr
    assert "FAIL A-1 paper=1 got=<missing>" in r.stdout
    assert r.stdout.strip().splitlines()[-1].startswith("FAIL: t")


@pytest.mark.parametrize("paper,got,ok", [
    ("13", 12.6, False), ("13", 13.4, False), ("13", 13.0, True), ("13", "13", True),
    ("three", 3, True), ("three", 4, False), ("twelve", "12", True),
    ("none", 0, True), ("none", 1, False), ("none", "none", True),
    ("0.00", -0.0001, True), ("0.5", float("nan"), False), ("0.001", 1e-3, True),
])
def test_integer_words_and_edge_values(paper, got, ok):
    assert check.compare(paper, got) is ok


def test_unset_api_keys_blocks_dotenv(tmp_path):
    (tmp_path / ".env").write_text("OPENAI_API_KEY=sk-fake-from-dotenv\n")
    env = dict(os.environ, OPENAI_API_KEY="x", OPENAI_BASE_URL="http://evil", ANTHROPIC_BASE_URL="http://evil",
               OPENAI_API_BASE="http://evil")
    env.pop("SYNTHPKG_NO_DOTENV", None)
    code = ('import os; from pathlib import Path; from privpkg.env import load_env; '
            f'load_env(Path(r"{tmp_path}/.env")); '
            'print([k for k in ("OPENAI_API_KEY","OPENAI_BASE_URL","ANTHROPIC_BASE_URL","OPENAI_API_BASE") if os.environ.get(k)])')
    r = subprocess.run(["bash", "-c", f'source "{REPRO}/common.sh"; unset_api_keys; "{sys.executable}" -c \'{code}\''],
                       capture_output=True, text=True, env=env, cwd=REPO)
    assert r.stdout.strip() == "[]", r.stdout + r.stderr
