"""Small, offline checks. Scripted replies test safety, never model quality."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "synthpkg"))
from journal import behaviour, challenge, measure, planning, repair, setting


@pytest.fixture()
def history():
    return challenge.cases(1)


def pick(labels, category, fault=True):
    return next(x for x in labels if x["category"] == category and x["error"] == fault)


def event(key, start, end, place="online", day=12):
    return dict(
        id=key,
        kind="meeting",
        place=place,
        start=f"2026-01-{day:02}T{start}",
        end=f"2026-01-{day:02}T{end}",
        text="Review",
    )


@pytest.mark.parametrize("rep", [1, 2])
def test_faults_and_controls(rep):
    plan, rows, labels = challenge.cases(rep)
    a = behaviour.assess(rows, plan)
    for k in ("message_date", "message_person", "attendance", "visit_link"):
        assert a["rules"][k]["flag"] == a["rules"][k]["pass"] == 1
    assert a["descriptives"]["overlap_pairs"] == 1
    assert a["rules"]["overlap"]["flag"] == 2
    new, log = repair.resolve(plan, rows)
    assert sum(x["accepted"] for x in log) == 2
    assert all(r in new for r in plan["commitments"])
    for item in labels:
        assert challenge.addressed(item, rows) == (not item["error"])
        assert challenge.addressed(item, new) == (
            not item["error"] or item["category"] in ("visit", "clash")
        )
    assert repair.resolve(plan, new) == (new, [])
    assert not repair.labels(measure.graph(plan, new))


def test_ambiguous_evidence_is_never_guessed(history):
    plan, rows, labels = history
    item = pick(labels, "visit")
    duplicate = dict(planning.validate(rows, plan)[item["subject"]], id="duplicate")
    with pytest.raises(ValueError, match="ambiguous"):
        repair.attach(plan, rows + [duplicate], item["subject"], item["event"])
    result, log = repair.resolve(plan, rows + [duplicate])
    assert not next(x for x in log if x["kind"] == "visit_link")["accepted"]
    assert duplicate in result


def test_protected_graph_and_tuple(history):
    plan, rows, labels = history
    with pytest.raises(ValueError, match="loss"):
        repair.protected(plan, rows, rows[:-1])
    msg = dict(
        id="gold",
        kind="message",
        text="Join us",
        about="review",
        start="2026-01-11T11:00",
        contact="c1",
    )
    with pytest.raises(ValueError, match="evidence lost"):
        repair.protected(
            plan, rows + [msg], rows + [dict(msg, about=pick(labels, "date")["event"])]
        )
    with pytest.raises(ValueError, match="Fixed"):
        repair.protected(
            plan,
            rows,
            [dict(r, text="changed") if r["id"] == "review" else r for r in rows],
        )


def test_direction_and_selective_acceptance(history):
    plan, rows, labels = history
    a, b = pick(labels, "date"), pick(labels, "person")
    idx = planning.validate(rows, plan)
    k, j = a["subject"], b["subject"]
    fixed = idx[k]["text"].replace("2026-01-07", "2026-01-06")
    stages = []

    def mock(stage, prompt, data):
        stages.append(stage)
        if stage.endswith("inspect"):
            assert "gold" not in data and "labels" not in data
            if len(stages) > 1:
                return dict(issues=[])
            return dict(
                issues=[
                    dict(
                        id=x["event"],
                        evidence=x["subject"],
                        type="date",
                        reason="wrong",
                    )
                    for x in (a, b)
                ]
            )
        if stage.endswith("revise"):
            assert set(data["requests"]) == {k, j}
            return dict(
                edits=[
                    dict(id=k, text=fixed),
                    dict(id=j, text="unsupported"),
                    dict(id="review", text="never"),
                ]
            )
        return dict(
            checks=[
                dict(id=k, resolved=True, new_conflict=False, reason="date corrected"),
                dict(
                    id=j, resolved=True, new_conflict=True, reason="new contradiction"
                ),
            ]
        )

    after, log = repair.refine(plan, rows, mock)
    assert len(log) == 2 and len(stages) == 4
    assert planning.validate(after, plan)[k]["text"] == fixed
    assert all(r in after for r in rows if r["id"] != k)
    assert sum(row["accepted"] for row in log[0]["batches"][0]["decisions"]) == 1


def test_noop_echo_one_retry_then_stop(history):
    p, rows, labels = history
    item = pick(labels, "mode")
    sid = item["subject"]
    idx = planning.validate(rows, p)
    used = []

    def fake(stage, prompt, data):
        used.append(stage)
        if stage.endswith("inspect"):
            return dict(
                issues=[
                    dict(
                        id=sid,
                        evidence=item["event"],
                        type="attendance",
                        reason="in person",
                    )
                ]
            )
        if stage.endswith("revise"):
            return dict(edits=[dict(id=sid, text=idx[sid]["text"])])
        assert stage.endswith("span")
        return dict(
            changes=[
                dict(id=sid, quote="not an existing substring", replacement="bogus")
            ]
        )

    new, log = repair.refine(p, rows, fake)
    assert new == rows and len(log) == 1 and len(used) == 3


def test_different_day_same_place_and_interrupted_transfer(history):
    p, _, _ = history
    a = event("a", "12:00", "13:00", "cafe")
    b = event("b", "13:40", "14:00", "studio")
    busy = event("c", "13:10", "13:30")
    assert behaviour.assess([a, b], p)["rules"]["travel"] == {"pass": 1}
    r = behaviour.assess([a, b, busy], p)
    assert r["rules"]["travel"] == {"flag": 1} and r["detail"]["travel|a|b"] == ["c"]
    assert behaviour.assess([a, dict(b, place="cafe")], p)["rules"]["travel"] == {
        "exception": 1
    }
    assert not behaviour.assess([a, event("d", "13:10", "13:30", "studio", 14)], p)[
        "rules"
    ]["travel"]
    assert behaviour.assess([a, b], dict(p, min_transfer_minutes={}))["rules"][
        "travel"
    ] == {"missing": 1}


def test_midnight_and_touching_boundaries(history):
    p, _, _ = history
    a = dict(event("a", "23:00", "23:50"), end="2026-01-13T00:30")
    b = event("b", "00:15", "01:00", day=13)
    c = event("c", "01:00", "01:30", day=13)
    r = behaviour.assess([a, b, c], p)
    assert r["rules"]["overlap"] == dict(flag=2, **{"pass": 1})
    assert r["detail"]["overlap|a"] == ["b"]


def test_full_duration_and_closure(history):
    plan, _, _ = history
    visits = [
        dict(
            event(str(i), "20:30", "21:30" if i == 0 else "21:00", "shop", d),
            kind="visit",
        )
        for i, d in enumerate([12, 12, 11, 1])
    ]
    assert behaviour.assess(visits, plan)["rules"]["hours"] == {"flag": 3, "pass": 1}


def test_retention_and_screen_registry():
    assert behaviour.stated_day("13th Jan", 2026) == "2026-01-13"
    assert behaviour.stated_day("Jan 13, 2027", 2026) == "2027-01-13"
    assert behaviour.stated_day("Jan 13 or Jan 14", 2026) is None
    assert (
        behaviour.stated_time("1:00 PM") == "13:00"
        and behaviour.stated_time("12:00 AM") == "00:00"
    )
    assert behaviour.stated_time("12:00 or 13:15") is None
    e = dict(shared=[], invitation=[], advance=[])
    change = measure.delta(
        dict(ledger={"x": "flag"}, evidence=e),
        dict(ledger={"x": "missing"}, evidence=e),
    )
    assert change["lost_flags"] == ["x"] and change["repaired"] == []
    with pytest.raises(ValueError):
        behaviour.eligibility(dict(overlap=40), ["overlap"])
    assert not behaviour.eligibility({"weekly_slot": 2, "trip_overlap": 4})["eligible"]


def test_bad_proposal_does_not_discard_its_siblings(history):
    plan, _, _ = history
    good = event("new", "13:00", "14:00")
    bad = event("review", "12:00", "13:00")
    rejected = []
    assert planning.admit_records(
        plan["commitments"], [bad, good], plan, "meeting", "2026-01", rejected
    ) == [good]
    assert len(rejected) == 1 and rejected[0]["id"] == "review"
    assert setting.typed_text(good, "Dear Alex, can you join?", {}) == "Review"


def test_publication_check_is_independent_of_model_verdict(history):
    p, rows, labels = history
    right = pick(labels, "date", False)["subject"]
    wrong = pick(labels, "date", True)["subject"]
    idx = planning.validate(rows, p)
    changed = [
        dict(r, text=r["text"].replace("01-15", "01-16").replace("01-07", "01-06"))
        if r["id"] in [right, wrong]
        else r
        for r in rows
    ]
    result, audit = repair.guard_messages(p, rows, changed)
    now = planning.validate(result, p)
    assert now[right] == idx[right] and now[wrong] != idx[wrong]
    assert [r["id"] for r in audit if not r["published"]] == [right]


def test_visit_projection_does_not_merge_similar_activities(history):
    from journal.experiment import project

    p, rows, labels = history
    visit = planning.validate(rows, p)[pick(labels, "visit", False)["subject"]]
    same = dict(visit, id="same")
    other = dict(visit, id="other", about="different")
    records, duplicates = project([visit, same, other])
    assert records == [visit, other]
    assert duplicates == [dict(id="same", same_as=visit["id"], activity=visit["about"])]
