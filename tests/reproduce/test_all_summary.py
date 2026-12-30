"""Tests for the all.sh summary parser."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "reproduce" / "lib"))
import all_summary as s  # noqa: E402

P = "PASS: ontology  (paper: 50 claims; observed: 50/50 PASS)  [77s]"
F = "FAIL: travel  (paper: 57 claims; observed: 56/57 PASS)  [10s]"
K = "SKIP: ontology  (paper: n/a; observed: Java not found)  [1s]"


def test_parse_final_takes_last_matching_line():
    assert s.parse_final("noise\n49/50 PASS\n" + P + "\n") == ("PASS", "ontology", "50 claims", "50/50 PASS", 77)
    assert s.parse_final("no final line here") is None


def test_all_pass():
    text, verdict, code = s.summarize([("a", s.parse_final(P)), ("b", s.parse_final(P))])
    assert verdict.startswith("ALL PASS") and code == 0
    assert "| result | paper | observed | status | time |" in text


def test_skip_is_not_pass():
    _, verdict, code = s.summarize([("a", s.parse_final(P)), ("b", s.parse_final(K))])
    assert verdict.startswith("PASS WITH SKIPS") and code == 2


def test_fail_and_missing_line_fail():
    assert s.summarize([("a", s.parse_final(P)), ("b", s.parse_final(F))])[2] == 1
    assert s.summarize([("a", s.parse_final(P)), ("b", None)])[2] == 1
