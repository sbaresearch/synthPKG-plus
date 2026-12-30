from paired_long.call_comparison.baseline import nearest, rank_options
from paired_long.call_comparison.judge import blinded, verdict


def test_closest_not_first():
    assert nearest("16:00", "16:10", ["15:00", "16:30", "19:00"], []) == "16:30"


def test_earlier_breaks_a_tie():
    assert nearest("14:00", "14:02", ["15:00", "13:00"], []) == "13:00"


def test_buffer_and_previous_choices():
    busy = [(12 * 60, 12 * 60 + 10, "allocated")]
    assert nearest("11:30", "11:36", ["12:00", "12:15"], busy) == "12:15"
    assert nearest("11:30", "11:36", ["11:50", "12:00"], busy) == "11:30"
    assert nearest("11:30", "11:36", [], busy) == "11:30"
    assert rank_options("11:45", "11:55", ["11:45", "12:15"], busy) == [
        (0, "11:45"),
        (30, "12:15"),
    ]


def test_blinded():
    r = dict(
        day="2024-01-01",
        role="friend",
        direction="outgoing",
        seconds=140,
        calendar=[],
        start="15:00",
    )
    row = dict(r=r, rule="14:00", llm="16:00", flip=1)
    first, key = blinded([row], 0)
    second, other = blinded([row], 1)
    assert first["x0"]["A"] == second["x0"]["B"] == "16:00"
    assert first["x0"]["B"] == second["x0"]["A"] == "14:00"
    assert key["x0"]["A"] == other["x0"]["B"] == "llm"
    assert not any(token in str(first) for token in ["llm", "rule", "15:00"])
    assert verdict(key["x0"]["A"], other["x0"]["A"]) == "disagreement"
    assert verdict(key["x0"]["A"], other["x0"]["B"]) == "llm"
    assert verdict("equal", "equal") == "equal"
    assert verdict("uncertain", "equal") == "disagreement"
