"""Synthetic fixtures only. No API credentials, sampled pilot cases or gold outcomes."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from behavioural_pilot import judge, pair
from journal import behavioural_choices as bc
from journal import behavioural_refinement as br
from journal import planning, setting


@pytest.fixture
def case():
    plan = dict(
        setting.prepare(*planning.setup("DE-frequent_traveler", 1))[1], commitments=[]
    )
    event = dict(
        id="e",
        kind="meeting",
        contact="c1",
        text="Design session",
        place="office",
        start="2026-01-21T11:00",
        end="2026-01-21T11:30",
    )
    note = dict(
        id="n",
        kind="message",
        text="Invitation for 11:00 with Alex.",
        contact="c1",
        start="2026-01-17T11:45",
        about="e",
    )
    visit = dict(
        id="v",
        kind="visit",
        about="e",
        text="Design session",
        place="office",
        start=event["start"],
        end=event["end"],
    )
    return plan, [event, note, visit], {"e": ["2026-01-21T09:00", "2026-01-21T18:00"]}


def edit(case, field, value):
    p, rows, f = case
    return br.change(
        p, rows, br.groups(p, rows, f)["e"], dict(field=field, value=value), f, []
    )


def test_contact_moves_with_linked_invitation(case):
    a = edit(case, "contact", "c2")
    assert a[0]["contact"] == a[1]["contact"] == "c2"
    assert a[1]["text"] == "Invitation for 11:00 with Sam."
    assert a[2] == case[1][2] and case[1][1]["contact"] == "c1"


def test_move_linked_visit_without_moving_dispatch(case):
    a = edit(case, "start", "13:30")
    assert a[0]["start"] == a[2]["start"] == "2026-01-21T13:30"
    assert a[0]["end"] == a[2]["end"] == "2026-01-21T14:00"
    assert a[1]["start"] == case[1][1]["start"] and "13:30" in a[1]["text"]
    a = edit(case, "place", "studio")
    assert a[0]["place"] == a[2]["place"] == "studio"


@pytest.mark.parametrize(
    "field,value",
    [
        ("contact", "c1"),
        ("contact", "stranger"),
        ("start", "19:00"),
        ("place", "online"),
        ("text", "new"),
        ("start", "2026-01-24T11:00"),
    ],
)
def test_bad_proposals(case, field, value):
    with pytest.raises(ValueError):
        edit(case, field, value)


def test_no_unsafe_group_or_ambiguous_time(case):
    p, rows, f = case
    p["commitments"] = [dict(rows[0])]
    assert br.groups(p, rows, f) == {}
    p["commitments"] = []
    rows[1]["text"] = "Come at 11:00 or 11:30."
    with pytest.raises(ValueError, match="additional clock"):
        edit(case, "start", "14:00")
    rows.pop()
    with pytest.raises(ValueError, match="visit"):
        edit(case, "contact", "c2")


def test_group_by_full_slot_only(case):
    p, rows, f = case
    p["series"] = [
        dict(
            title="Design session",
            day_of_week=2,
            hour=11,
            duration_min=30,
            frequency="weekly",
        )
    ]
    assert not br.groups(p, rows, f)
    later = dict(rows[0], id="second", start="2026-01-28T11:00", end="2026-01-28T11:30")
    g = br.groups(p, rows + [later], f)["e"]
    assert g["ids"] == ["e", "second"] and g["fields"] == ["contact"]
    p["series"].append(dict(p["series"][0]))
    assert br.groups(p, rows + [later], f) == {}


def test_cannot_add_conflicts_change_answers_or_remove_a_check():
    a = dict(shacl=[], evidence={"fixed": 1}, ledger={"visit|x": "pass"})
    for delta in [
        dict(shacl=[["new"]]),
        dict(evidence={}),
        dict(ledger={}),
        dict(ledger={"visit|x": "flag"}),
    ]:
        with pytest.raises(ValueError):
            br.preserved(a, {**a, **delta})


def test_critic_must_identify_the_right_events(case):
    p, rows, f = case

    def call(stage, prompt, data):
        assert stage == "critic-1"
        return dict(
            concerns=[dict(group="e", evidence=["fiction"], reason="bad citation")]
        )

    after, log, _, _ = br.run(p, rows, f, [], call)
    assert rows == after and len(log[0]["invalid"]) == 1


@pytest.mark.parametrize(
    "choice,approved,changed",
    [
        ("KEEP", True, False),
        ("contact=c2", False, False),
        ("contact=c2", True, True),
        ("contact=unknown", True, False),
    ],
)
def test_end_to_end_and_abstention(case, choice, approved, changed):
    p, rows, f = case

    def call(stage, prompt, data):
        assert "evidence" not in data and "ledger" not in data
        if stage == "critic-1":
            return dict(
                concerns=[
                    dict(
                        group="G01",
                        reason="Check roles",
                        alternative="Roles may overlap",
                    )
                ]
            )
        if stage == "editor-1":
            opts = data["options"]["G01"]["choices"]
            assert "KEEP" in opts and "contact=c1" not in opts
            return dict(selections=[dict(group="G01", choice=choice, reason="test")])
        assert stage == "verify-1"
        return dict(verdicts=[dict(group="G01", accept=approved, reason="test")])

    new, log, b, a = br.run(p, rows, f, [], bc.Choices(call, p, f, []))
    assert (rows != new) == changed and len(log) == 1 and a["evidence"] == b["evidence"]


def test_judging_is_order_robust_and_blinded(case):
    p, rows, _ = case
    sample = pair(p, rows, edit(case, "contact", "c2"))
    assert not {"planner", "edit", "verified", "scores", "profile"} & sample.keys()

    def left(stage, prompt, data):
        return dict(preference="A", reason="always first")

    assert judge(left, sample, "test")["outcome"] == "order-sensitive"

    def always_new(stage, prompt, data):
        return dict(preference="A" if data["A"] == sample["B"] else "B", reason="test")

    assert judge(always_new, sample, "test")["outcome"] == "after"
