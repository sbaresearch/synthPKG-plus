"""Small development fixtures. The validation histories are never test inputs."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from journal import blind, measure, participants, planning, setting
from journal import coordinated as c
from journal.common import read, save


@pytest.fixture()
def plan():
    return dict(
        setting.prepare(*planning.setup("DE-frequent_traveler", 1))[1], commitments=[]
    )


def meeting(uid="m", **extra):
    return {
        **dict(
            kind="meeting",
            id=uid,
            place="office",
            start="2026-01-21T11:00",
            end="2026-01-21T11:30",
            text="Design huddle",
            contact="c1",
        ),
        **extra,
    }


def notice(**extra):
    return {
        **dict(
            kind="message",
            id="i",
            text="Review on 2026-01-21 at 11:00 with Alex.",
            contact="c1",
            start="2026-01-18T16:00",
            about="m",
        ),
        **extra,
    }


def visit(**extra):
    return {
        **dict(
            id="v",
            kind="visit",
            start="2026-01-21T11:00",
            end="2026-01-21T11:30",
            about="m",
            place="office",
            text="Design huddle",
        ),
        **extra,
    }


def test_assign_only_shared_and_keep_recurrence(plan):
    events = [
        meeting("a", text="Weekly team meeting"),
        meeting("b", text="Weekly team meeting"),
        meeting("p", text="Prepare figures"),
        meeting("s", text="Dinner with friends"),
    ]
    for e in events:
        e.pop("contact")

    def fake(stage, prompt, data):
        assert len(data["activities"]) == 3
        assert data["activities"]["a"]["occurrences"] == 2
        return dict(participants=dict(a="c2", p="solo", s="c3"))

    participants.assign(events, plan, call=fake)
    assert [e.get("contact") for e in events] == ["c2", "c2", None, "c3"]


def test_impossible_role_and_wrong_id_rejected(plan):
    e = meeting(text="Coffee with friends")
    e.pop("contact")
    with pytest.raises(ValueError):
        participants.assign([e], plan, call=lambda *a: {"participants": {"m": "c2"}})
    with pytest.raises(ValueError):
        participants.assign([e], plan, call=lambda *a: {"participants": {}})
    assert "contact" not in e


def test_anchor_and_background_preserved(plan):
    e = meeting(text="Design review with Alex", contact="c2")
    old = [e, notice(), visit()]
    new, log = c.resolve(plan, old)
    assert new[0]["contact"] == "c1" and e["contact"] == "c2"
    assert log[0]["accepted"]
    before = measure.graph(plan, old)
    after = measure.graph(plan, new)
    for k in [measure.BG, measure.PRIVATE]:
        assert set(before.graph(k)) == set(after.graph(k))
    p = dict(plan, commitments=[e])
    assert c.resolve(p, old)[0] == old


def test_no_guess_on_ambiguous_evidence(plan):
    e = meeting()
    del e["contact"]
    m = notice(id="i2", contact="c2", text="Sam here. Call at 11.")
    r = [e, visit(), notice(), m]
    assert c.resolve(plan, r)[0] == r
    one = [e, visit(), notice(text="Call at 11.")]
    assert c.resolve(plan, one)[0] == one


def test_cross_record_repair_is_atomic(plan):
    fixed = meeting("x", text="Fixed", place="online")
    r = [meeting(), notice(), visit(), fixed]
    p = dict(
        plan,
        commitments=[fixed],
        flexible={"m": ["2026-01-21T11:00", "2026-01-21T13:00"]},
    )
    result, log = c.resolve(p, r)
    assert result[0]["start"] == result[2]["start"] == "2026-01-21T12:00"
    assert result[0]["end"] == result[2]["end"] == "2026-01-21T12:30"
    assert "12:00" in result[1]["text"] and result[1]["start"] == r[1]["start"]
    assert result[3] == fixed and log[0]["ids"] == ["i", "m", "v"]
    assert c.resolve(p, result)[0] == result
    for extra in [
        dict(
            id="p",
            kind="purchase",
            start="2026-01-21T11:01",
            text="ticket",
            amount=6,
            category="leisure",
            about="m",
        ),
        notice(id="j", text="Come tomorrow."),
    ]:
        current = r + [extra]
        assert c.resolve(p, current)[0] == current
    assert c.resolve(plan, r)[0] == r


def test_illness_in_conditioning_never_exposed(plan):
    r = [meeting(), notice(), visit()]
    p = c.policy(plan, r)
    illness = dict(
        kind="health",
        id="private",
        start="2026-01-21T00:00",
        end="2026-01-21T23:59",
        text="Unavailable",
    )
    changed, _ = c.resolve(p, r, [illness])
    assert changed[0]["start"].startswith("2026-01-22") and illness not in changed
    assert "2026-01-22" in changed[1]["text"]


def test_repair_wrong_link_but_preserve_ambiguity(plan):
    r = [
        meeting(),
        visit(about="other"),
        meeting(
            "other", place="online", start="2026-01-21T13:00", end="2026-01-21T13:30"
        ),
    ]
    assert c.resolve(plan, r)[0][1]["about"] == "m"
    assert c.resolve(plan, r + [meeting("third")])[0][1]["about"] == "other"


def test_guarded_text_and_off_topic_deadlines(plan):
    rows = [meeting(), visit(), notice(text="Notes due by 2026-01-18 at 11:00.")]
    assert c.resolve(plan, rows)[0] == rows
    rows = [meeting(), visit(), notice(text="Call with Sam at 11:00 on 2026-01-18.")]
    after, _ = c.resolve(plan, rows)
    assert after[-1]["text"] == "Call with Alex at 11:00 on 2026-01-21."


def test_blinded_scoring_rejects_repeated_reviewer(tmp_path):
    save(
        tmp_path / "coordinator-key.json",
        dict(
            codes=dict(A=dict(Q10000="d"), B=dict(Q20000="d")),
            links=dict(d=[dict(study="test", method="unit")]),
        ),
    )
    for i, person in enumerate("AB", 1):
        save(
            tmp_path / (person + ".json"),
            dict(
                person=person,
                answers={
                    f"Q{i}0000": dict(
                        consistent="unclear", plausible="unclear", reason="test"
                    )
                },
            ),
        )
    a, b = tmp_path / "A.json", tmp_path / "B.json"
    with pytest.raises(ValueError):
        blind.score(tmp_path, [a, a])
    blind.score(tmp_path, [a, b])
    assert read(tmp_path / "agreement.json")["ordinal_alpha"] is None


def test_writer_fallback_kept_separate_from_refinement():
    from journal.writer_audit import check

    event = meeting()
    original = notice(text="Invitation to the session on 2026-01-21.")
    revised = notice(text="Reminder for the session on 2026-01-19.")
    result, log = check([event, original], [event, revised])
    assert result == [event, original] and log[0]["reasons"] == "date, message type"
    assert revised["text"].endswith("01-19.")
    bad = notice(text="Invitation to the session on 2026-01-04.")
    assert check([event, bad], [event, original]) == ([event, original], [])
