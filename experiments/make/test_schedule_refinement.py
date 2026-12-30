"""Offline checks for the follow-up. Neither keys nor network calls are required."""

from copy import deepcopy
from datetime import datetime

import full_behaviour as f
import pytest
from journal import planning, setting
from journal import schedule_refinement as sr


@pytest.fixture
def profile():
    return setting.prepare(*planning.setup("DE-frequent_traveler", 3))[1]


@pytest.mark.parametrize("i", range(12))
def test_move_preserves_anchor_visit_purchase_and_invitation(i, profile):
    data, label = f.fixture(profile, i, True)
    p, r, w, b = data.values()
    original = deepcopy(r)
    uid = label["uid"]
    assert not f.oracle(data, r, label)
    groups = sr.eligible(p, r, w, b)
    assert "anchor" not in groups
    g = groups[uid]
    assert g["ids"] == [uid]
    opts = sr.options(p, r, g, w, b)
    field, value = next(x for x in opts.values() if x[0] == "start")
    candidate = sr.change(p, r, g, field, value, w, b)
    assert r == original and f.oracle(data, candidate, label)
    base, result = (sr.br.audit(p, x, b) for x in (r, candidate))
    sr.guard(p, base, result, r, candidate, g, b, field)
    if i % 3 == 0:
        assert value[:10] > w[uid][0][:10]
    if i % 3 == 1:
        assert (
            g["grouping"] == "exception"
            and result["ledger"]["weekly_slot|" + uid] == "flag"
        )
        c, _ = f.fixture(profile, i, False)
        assert not any(
            "start" in a["fields"] for a in sr.eligible(*c.values()).values()
        )


def test_unsafe_moves(profile):
    data, label = f.fixture(profile, 2, True)
    p, r, w, b = data.values()
    g = sr.eligible(p, r, w, b)[label["uid"]]

    def go(t):
        return sr.change(p, r, g, "start", "2026-02-" + t, w, b)

    with pytest.raises(ValueError, match="window"):
        go("04T13:00")
    with pytest.raises(ValueError, match="infeasible"):
        go("03T10:30")
    r[-1]["category"] = "transport"
    with pytest.raises(ValueError, match="purchase"):
        go("03T13:00")
    r[-1]["category"] = "grocery"
    r[-1]["start"] = "2026-02-03T11:25"
    with pytest.raises(ValueError, match="purchase"):
        go("03T13:00")
    p["commitments"].append(r[1])
    with pytest.raises(ValueError, match="fixed"):
        go("03T13:00")


def test_safe_day_change():
    a, b = map(datetime.fromisoformat, ["2026-02-03T10:00", "2026-02-04T11:30"])
    assert (
        sr.resay("Tuesday 2026-02-03 at 10:00", a, b) == "Wednesday 2026-02-04 at 11:30"
    )
    for text in [
        "Tomorrow morning",
        "February 3",
        "Until 10:00",
        "10:00 or 11:00",
        "Wednesday",
        "3.2.2026",
    ]:
        with pytest.raises(ValueError):
            sr.resay(text, a, b)


@pytest.mark.parametrize("approve", [False, True])
def test_one_feedback_retry(approve, profile):
    data, label = f.fixture(profile, 1, True)
    choices = []

    def stub(stage, prompt, info):
        if stage.startswith("critic"):
            return dict(
                concerns=[dict(group="G01", reason="overlap", alternative="retain")]
            )
        if stage.startswith("editor"):
            opt = info["options"]["G01"]
            if choices:
                assert (
                    opt["verification_feedback"] == "conflict"
                    and choices[0] not in opt["choices"]
                )
            choices.append(opt["choices"][1])
            return dict(
                selections=[dict(group="G01", choice=choices[-1], reason="move")]
            )
        return dict(
            verdicts=[
                dict(
                    group="G01", accept=approve and len(choices) > 1, reason="conflict"
                )
            ]
        )

    after, log, _, _ = sr.run(*data.values(), stub)
    assert len(choices) == 2 and len(sr.decisions(log)) == 2
    assert f.oracle(data, after, label) == approve


def test_persistent_reservations(tmp_path):
    m = f.Meter(tmp_path, True)
    model = f.cross.ASTRA
    m.start("same", model, b"{}", 100)
    m.retry("same", model, b"{}", 100)
    m.finish("same", model, dict(input_tokens=20, output_tokens=30), 1.0)
    n = f.Meter(tmp_path, True)
    assert n.entries[0]["pending"] and not n.entries[1]["pending"]
    with pytest.raises(RuntimeError, match="budget"):
        n.start("next", model, b"{}", 375000)
    assert len(n.entries) == 2


def test_frozen_inputs_and_blind_requests(tmp_path):
    cases, labels = f.inputs()

    class Stub:
        meter = f.Meter(tmp_path)

        def call(self, r):
            assert "oracle" not in r["input"] and not r["store"]
            key = list(r["text"]["format"]["schema"]["properties"])[0]
            return {key: []}

    for key in ("set_01", "set_02", "check04_error", "check05_control"):
        result = f.refine(Stub(), key, cases[key], labels[key], "mini")
        if key.startswith("set"):
            assert len(result["labels"]) == 12
        else:
            assert result["untouched"]
