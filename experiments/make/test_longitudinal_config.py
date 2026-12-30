"""Checks of the file interface, independent of the study's scored outputs."""
import json

import pytest
import yaml
from longitudinal_design import DEFAULT_CONFIG, load_config, specification, variants
from longitudinal_run import check
from privpkg.generator.longitudinal import plan
from privpkg.namespaces import NAMED_GRAPHS as NG, PRIVPKG as P, SCHEMA as S
from rdflib import RDF


def test_released_cohort():
    data = load_config()
    results = json.loads((DEFAULT_CONFIG.parents[1] / "results/longitudinal/summary.json").read_text())
    assert len(data["profiles"]) == len(results["profiles"])
    for i, reference in enumerate(results["profiles"], 1):
        p, changes = specification(i, data)
        assert p.seed == reference["seed"]
        assert p.country_code == reference["country"]
        assert [[str(d), kind, args] for d, kind, args in changes] == [
            row["change"] for row in reference["pairs"]]


def test_input_validation(tmp_path):
    data = load_config()
    f = tmp_path / "cohort.yaml"
    f.write_text("profiles: []\nprofiles: []\n")
    with pytest.raises(ValueError, match="Repeated"):
        load_config(f)
    row = data["profiles"][0]
    row["changes"].reverse()
    with pytest.raises(ValueError, match="dates"):
        specification(1, data)
    row["changes"] = []
    row["typo"] = True
    with pytest.raises(ValueError, match="typo"):
        specification(1, data)
    del row["typo"]
    row["hobbies"] = ["Photography"]
    profile, changes = specification(1, data)
    assert not changes
    assert profile.generation_config.timeline["leisure_plans"][0]["hobbies"] == row["hobbies"]
    assert list(variants(0)) == [(0, "history")]
    assert list(variants(1)) == [(0, "unchanged"), (1, "history")]
    assert len(list(variants(3))) == 4


def test_optional_periods():
    data = load_config()
    row = data["profiles"][0]
    row.update(yaml.safe_load(DEFAULT_CONFIG.with_name("optional-periods.yaml").read_text()))
    p, changes = specification(1, data)
    ds, _ = plan(p, changes).render()
    g = ds.graph(NG["observed_pkg"])
    assert check(g)["violations"] == 0
    tutorials = set(g.subjects(RDF.type, P.RequiredTutorial))
    assert len({g.value(t, P.duringStudy) for t in tutorials}) == 2
    for event in tutorials:
        course = g.value(event, P.duringStudy)
        assert g.value(event, P.period) == course
        [mail] = g.subjects(S.about, event)
        assert g.value(mail, S.sender) == g.value(course, P.agent)
    [treatment] = g.subjects(RDF.type, P.TreatmentPeriod)
    assert list(g.subjects(P.period, treatment))
    legs = list(g.subject_objects(P.usesVehicle))
    assert legs
    for leg, ownership in legs:
        assert (g.value(ownership, P.asset), RDF.type, S.Car) in g
        assert g.value(ownership, S.startDate) <= g.value(leg, S.startDate) <= g.value(ownership, S.endDate)
    row["periods"].append(dict(row["periods"][-1], id="other"))
    with pytest.raises(ValueError, match="one vehicle"):
        specification(1, data)

def test_social_settings():
    from privpkg.generator.social_graph import _link_settings
    assert _link_settings({"academic_conference_prob": 0.125})["academic_conference_prob"] == 0.125
    for changes in ({"academic_conference_prob": 1.1}, {"colleague_meeting_count": -1},
                    {"unknown_link_option": 1}):
        with pytest.raises(ValueError):
            _link_settings(changes)
