from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from journal import planning, setting
from journal.mini import Api
from journal.safeguards import conflicts, linked_batches, platforms


def fixture(n):
    plan = setting.prepare(
        *planning.setup("AT-student", 3, 27113, inputs=(18, 1 / 3, 1 / 3, 1 / 3))
    )[1]
    meetings = [
        dict(
            kind="meeting",
            id=f"day{i}",
            contact="c1",
            text="Briefing",
            place="office",
            start=(datetime(2026, 2, 1, 10) + timedelta(days=i)).isoformat(
                timespec="minutes"
            ),
            end=(datetime(2026, 2, 1, 11) + timedelta(days=i)).isoformat(
                timespec="minutes"
            ),
        )
        for i in range(n)
    ]
    return plan, meetings


def test_full_capacity_for_invites_and_stable_links():
    plan, ms = fixture(26)
    rows = plan["commitments"] + ms
    calls = []

    def call(stage, prompt, data):
        requested = data["shared"]
        calls.append(len(requested))
        schema = Api(Path("trial_01")).request(stage, prompt, data)["text"]["format"][
            "schema"
        ]
        assert schema["properties"]["records"]["maxItems"] == 2 * len(requested)
        return dict(
            records=[
                dict(
                    kind="message",
                    text="Briefing",
                    id=f"m{j}",
                    start="2026-01-30T12:30",
                    contact="c1",
                    about=i,
                )
                for j, i in enumerate(requested)
            ]
        )

    response = linked_batches(
        rows,
        plan,
        "2026-02",
        dict(kind="message", plan=plan, earlier=ms, shared={m["id"]: "c1" for m in ms}),
        "",
        call,
    )
    assert not response["unresolved"]
    assert calls == [12, 12, 2]
    assert len(planning.validate(rows, plan)) == 54


def test_empty_then_partial_and_one_persistent_gap():
    plan, ms = fixture(26)
    rows = plan["commitments"] + ms
    calls = []

    def call(stage, prompt, data):
        ids = data["sites"]
        calls.append(ids)
        if "visit-0-batch-0" in stage:
            return dict(records=[])
        return dict(
            records=[
                dict(
                    kind="visit",
                    text="Visit",
                    id=f"v{j}",
                    start=m["start"],
                    end=m["end"],
                    place="office",
                    about=m["id"],
                )
                for j, m in enumerate(data["earlier"])
                if m["id"] != "day3"
            ]
        )

    r = linked_batches(
        rows,
        plan,
        "2026-02",
        dict(kind="visit", plan=plan, earlier=ms, sites=[m["id"] for m in ms]),
        "",
        call,
    )
    assert r["unresolved"] == ["day3"] and [len(x) for x in calls] == [
        24,
        2,
        8,
        8,
        8,
        1,
    ]
    assert (
        calls[-1] == ["day3"] and len([m for m in rows if m["kind"] == "visit"]) == 25
    )
    assert Counter(j for x in calls for j in x)["day25"] == 1


def test_day_and_platform():
    e = dict(start="2026-02-09T09:00", place="online", text="Team meeting")
    assert conflicts("Mon Zoom", "Tue Zoom", e, "Meeting (Zoom)")
    assert conflicts("Mon Zoom", "Mon", e, "Meeting (Zoom)")
    assert conflicts("Mon Zoom", "Zoom", e, "Meeting (Zoom)")
    assert conflicts("Team call", "Team call (Webex)", e, "Team call")
    assert conflicts("Mon Zoom", "Mon Teams", e, "Team call")
    assert not conflicts(
        "Tues Google Meet", "Monday MS Teams", e, "Meeting (Microsoft Teams)"
    )
    assert not conflicts("Mon Zoom", "Monday Zoom", e, "Meeting (Zoom)")
    assert not platforms("two teams")
    assert platforms("MS teams") == platforms("Teams") == platforms("Microsoft Teams")


def test_known_monthly_coverage_and_no_invented_visits():
    plan, ms = fixture(4)
    rows = plan["commitments"] + ms

    def empty(stage, prompt, data):
        return dict(records=[])

    r = linked_batches(
        rows,
        plan,
        "2026-02",
        dict(kind="visit", plan=plan, earlier=ms, sites=[m["id"] for m in ms]),
        "",
        empty,
    )
    assert len(r["unresolved"]) == 4 and len(r["attempts"]) == 3
    assert not [m for m in rows if m["kind"] == "visit"]
