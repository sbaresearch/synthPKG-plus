"""Small independent unit fixtures for generation, review and attribution."""

import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "synthpkg"))
from journal import draft, holdout, planning, semantic, setting, writer_audit


@pytest.fixture
def plan():
    return dict(
        setting.prepare(*planning.setup("DE-frequent_traveler", 1))[1], commitments=[]
    )


def event(**kw):
    return dict(
        dict(
            kind="meeting",
            id="h",
            place="online",
            contact="c1",
            text="Design call",
            start="2026-01-21T11:00",
            end="2026-01-21T11:30",
        ),
        **kw,
    )


def notice(**kw):
    return dict(
        dict(
            kind="message",
            id="i",
            about="h",
            start="2026-01-19T13:00",
            contact="c1",
            text="Invitation to design call on 2026-01-21",
        ),
        **kw,
    )


@pytest.mark.parametrize(
    "text",
    [
        "Reminder for 2026-01-21",
        "Invitation on 2026-01-22",
        "Invitation on 21 January 2026 at 11:30",
        "Invitation for tomorrow",
        "Invitation on 2026-01-21 or 2026-01-22",
    ],
)
def test_writer_fallback_keeps_kind_time_date(plan, text):
    original = [event(), notice()]
    protected, log = writer_audit.protect(plan, original, [event(), notice(text=text)])
    assert (
        protected[1]["text"]
        == "Invitation to design call on 2026-01-21. Start time: 11:00."
    )
    assert log[0]["id"] == "i"
    assert original[1] == notice()


def test_writer_valid_and_immutable(plan):
    src = [event(), notice()]
    text = "Invitation to the design call on 21 January 2026 at 11:00."
    new = [event(), notice(text=text)]
    assert writer_audit.protect(plan, src, new) == (new, [])
    with pytest.raises(ValueError):
        writer_audit.protect(plan, src, [event(), notice(contact="c2")])
    with pytest.raises(ValueError):
        writer_audit.protect(plan, src, [event()])


def test_no_payment_changes_and_bundle_preserved(plan):
    meeting = event(place="office")
    linked = dict(meeting, kind="visit", id="v", about="h")
    linked.pop("contact")
    sick = dict(
        kind="health",
        id="s",
        start="2026-01-21T08:00",
        end="2026-01-21T18:00",
        text="Sick",
    )
    payment = dict(
        kind="purchase",
        id="bill",
        start="2026-01-22T11:10",
        text="Lunch",
        category="leisure",
        amount=6,
        about="h",
    )
    raw = [meeting, linked, notice(), payment, sick]
    original = deepcopy(raw)
    result, log = draft.reconcile(plan, raw)
    assert raw == original and result[3:] == raw[3:]
    assert result[0]["start"] == result[1]["start"] == "2026-01-22T11:00"
    assert "2026-01-22" in result[2]["text"] and result[2]["start"] == raw[2]["start"]
    assert log[0]["action"] == "reschedule"
    payment["start"] = "2026-01-25T14:00"
    result, log = draft.reconcile(plan, raw)
    assert result == raw and log[0]["action"].startswith("unresolved")
    assert draft.reconcile(dict(plan, commitments=[meeting]), raw)[0] == raw


def test_series_excludes_only_same_week_and_party(plan):
    title = plan["series"][0]["title"]
    a = event(text=title, start="2026-01-19T09:00", end="2026-01-19T10:00")
    b = event(id="b", text=title, start="2026-01-21T09:00", end="2026-01-21T10:00")
    c = event(id="c", text=title, start="2026-01-26T09:00", end="2026-01-26T10:00")
    d = dict(b, id="d", contact="c2", start="2026-01-22T09:00", end="2026-01-22T10:00")
    result, log = draft.reconcile(plan, [a, b, c, d, notice(about="b")])
    assert [r["id"] for r in result] == ["h", "c", "d"]
    assert log[0]["excluded"] == ["b", "i"]
    assert draft.reconcile(dict(plan, commitments=[a, b]), [a, b])[0] == [a, b]


def test_trip_components_relink_without_changing_purchase(plan):
    trip = dict(
        kind="trip",
        id="t",
        start="2026-01-14T08:00",
        end="2026-01-16T18:00",
        place="Vienna",
        text="Course",
    )
    leg = dict(trip, id="leg", end="2026-01-14T12:00", text="Train ride")
    booking = dict(
        kind="booking",
        id="b",
        about="leg",
        place="Vienna",
        start=leg["start"],
        text="Reservation",
    )
    cost = dict(
        id="p",
        kind="purchase",
        category="transport",
        about="t",
        amount=32,
        start="2026-01-11T09:00",
        text="Ticket",
    )
    other = dict(leg, id="other", place="Rome")
    result, log = draft.reconcile(
        dict(plan, commitments=[trip]), [trip, leg, booking, cost, other]
    )
    assert result == [trip, dict(booking, start=cost["start"], about="t"), cost, other]
    assert log[0]["proposal"] == leg and log[0]["relinked"] == ["b"]
    assert booking["about"] == "leg"


def test_context_is_bounded_and_excludes_answer_keys(plan):
    rows = [
        event(),
        notice(),
        event(id="j", text="Second design call"),
        notice(id="other", about="j"),
    ]
    groups = list(semantic.contexts(dict(plan, oracle="secret", gold=5), rows, limit=1))
    assert len(groups) == 2 and "secret" not in repr(groups)
    assert groups[0][0]["activity"]["id"] == "h"
    assert groups[0][0]["activity"]["counterpart"] == plan["contacts"]["c1"][0]


def test_evidence_and_rescore_required(plan):
    src = [event(), notice(text="Call with Sam about the design.")]
    corrected = "Call with Alex about the design."

    def fake(stage, prompt, data):
        if stage.endswith("-inspect"):
            if data["records"][0]["text"] == corrected:
                return dict(issues=[])
            return dict(
                issues=[
                    dict(id="i", activity="h", quote="Sam", reason="wrong participant")
                ]
            )
        if stage.endswith("-revise"):
            return dict(edits=[dict(id="i", text=corrected)])
        return dict(approved=["i"])

    result, log = semantic.refine(plan, src, fake)
    assert result == [src[0], dict(src[1], text=corrected)]
    assert len(log) == 2 and log[0]["accepted"] == ["i"]

    def veto(stage, prompt, data):
        return (
            dict(approved=[])
            if stage.endswith("-verify")
            else fake(stage, prompt, data)
        )

    assert semantic.refine(plan, src, veto)[0] == src
    for quote, activity in [("Wrong statement", "h"), ("Sam", "invalid")]:

        def invented(stage, prompt, data):
            assert stage.endswith("-inspect")
            return dict(
                issues=[dict(id="i", activity=activity, quote=quote, reason="conflict")]
            )

        assert semantic.refine(plan, src, invented)[0] == src


def test_no_edit_to_payment_and_no_unsupported_date(plan):
    purchase = dict(
        kind="purchase",
        id="p",
        about="h",
        start="2026-01-21T11:11",
        amount=40,
        category="leisure",
        text="Museum ticket",
    )

    def fake(stage, prompt, data):
        assert stage.endswith("-inspect")
        return dict(
            issues=[dict(id="p", activity="h", quote="Museum", reason="unclear")]
        )

    rows = [event(), purchase]
    result, log = semantic.refine(plan, rows, fake)
    assert result == rows and log[0]["flags"][0]["id"] == "p"
    assert not semantic.grounded(
        "Call on 21 January 2026", "Call on 24 January 2026", event()
    )
    assert not semantic.grounded("Call at 11:00", "Call", event())


def test_heldout_generation_repeatable():
    a = holdout.make(189, 1)
    holdout.make(300, 1)
    assert a == holdout.make(189, 1)


def test_protocol4_no_independent_trip_screen(tmp_path):
    from journal import analysis
    from journal.common import read, save

    save(
        tmp_path / "design.json",
        dict(profiles=["example"], runs=1, mode="matched", protocol=4),
    )
    analysis.analyse(tmp_path)
    assert read(tmp_path / "analysis.json")["coverage"]["independent"] == []
    save(
        tmp_path / "development-rules.json",
        dict(
            independent=["trip_overlap"],
            source="dev",
            justification="test",
            minimum_assessable={"trip_overlap": 21},
        ),
    )
    with pytest.raises(ValueError, match="generation diagnostic"):
        analysis.analyse(tmp_path)


@pytest.mark.parametrize(
    "date,ok",
    [
        ("21 January 2026", True),
        ("January 21, 2026", True),
        ("21st Jan 2026", True),
        ("21 January", False),
        ("22 January 2026", False),
        ("21 January 2025", False),
        ("2026-01-21 or 22 January 2026", False),
        ("", False),
    ],
)
def test_comparing_complete_dates(plan, date, ok):
    from journal import repair

    src = [event(), notice(text="Design session on 2026-01-20.")]
    edited = [event(), notice(text=f"Design session on {date}.")]
    result, audit = repair.guard_messages(plan, src, edited, written_dates=True)
    assert audit[0]["published"] == ok
    assert result == (edited if ok else src)
    if date == "21 January 2026":
        assert repair.guard_messages(plan, src, edited)[0] == src


def test_distinct_lecture_slots_do_not_displace_each_other(plan):
    from journal.behaviour import assess

    plan = dict(
        plan,
        series=[
            dict(frequency="weekly", title="Lecture", day_of_week=d, hour=10)
            for d in (0, 2)
        ],
    )
    rows = [
        event(
            id=f"a{d}",
            text="Lecture",
            start=f"2026-01-{d}T10:00",
            end=f"2026-01-{d}T11:30",
        )
        for d in (19, 21)
    ]
    assert draft.reconcile(plan, rows) == (rows, [])
    assert assess(rows, plan)["rules"]["weekly_slot"] == {"pass": 2}
    rows.append(
        event(
            id="off", text="Lecture", start="2026-01-22T10:00", end="2026-01-22T11:30"
        )
    )
    assert draft.reconcile(plan, rows)[0] == rows
    assert assess(rows, plan)["rules"]["weekly_slot"] == {"pass": 2, "flag": 1}
