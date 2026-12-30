import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from journal.writer_audit import restore_titles
from life_changes import designs, expected, observe, scenario
from message_audit import get_weekday
from transfer import roster


def test_replication_is_separate():
    main, _ = roster()
    replication, _ = roster(True)
    assert len(main) == 18 and len(replication) == 6
    assert len({k.split("-", 1)[1] for k in replication}) == 6
    for key, (_, plan, seed) in replication.items():
        assert seed != main[key][2]
        assert any(plan[k] != main[key][1][k] for k in ("age", "job", "city"))


def test_shift_coincident_boundaries():
    i, t = list(designs())[2]
    base = scenario(i, t)
    original, meta = observe(base, t)
    assert meta["phases"] == 4 and not meta["phase_errors"]
    assert original == expected(base, t)
    later = dict(t, move=t["move"] + timedelta(days=91))
    v = scenario(i, later)
    changed, m = observe(v, later)
    assert m["phases"] == 5 and not m["transition_errors"]
    assert changed == expected(v, later)
    assert {k[1] for k in changed if original[k] != changed[k]} == {"commute"}


def test_restore_missing_topics_does_not_change_frozen_history():
    raw = [
        dict(id="x", text="...", kind="meeting"),
        dict(id="y", text="1:1", kind="meeting"),
    ]
    schedule = [
        dict(id="x", text="Team review"),
        dict(id="y", text="Individual meeting"),
    ]
    out, ids = restore_titles(raw, schedule)
    assert ids == ["x"] and raw[0]["text"] == "..."
    assert out[0]["text"] == "Team review" and out[1] == raw[1]


def test_weekday_cue_is_exploratory():
    assert get_weekday("We meet on Tue") == "tue"
    assert get_weekday("Call Monday at 12") == "mon"
    assert get_weekday("Move it from Monday to Friday") == ""
    assert not get_weekday("Money arrives soon")
