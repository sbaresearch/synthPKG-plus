"""Small falsification cases for the dated generator and CQ12."""
from copy import deepcopy
from types import SimpleNamespace
import random

import pytest
from rdflib import Graph,Literal,Namespace,URIRef
from rdflib.namespace import SKOS
from privpkg.generator.record_choices import load_catalog, choose, project, add_topic, DATA, P, S
from cohort_cq import PREFIX, cq12

L=Namespace("https://w3id.org/llm-persona#")
ME=DATA["example"]
D=DATA["example_dietary"]
E=DATA["example_entertainment_0"]

def match(g,private):
    rows=[[str(x) if x is not None else None for x in r] for r in g.query(PREFIX+cq12.QUERY.replace("@me",ME.n3()))]
    return cq12.score(rows,ME,private)

@pytest.mark.parametrize('link',[P.hasOnlineOrder,P.hasTransaction])
def test_food_retrieval_and_attribution(link):
    g,private=Graph(),Graph()
    private.add((ME,P.hasDietaryPreference,D))
    topic=add_topic(g,"rice")
    g.add((topic,SKOS.inScheme,URIRef(f"{P}scheme/food")))
    for record,pred,text in [(DATA.visit,P.hasLocationVisit,"Mushroom rice"),(DATA.buy,link,"Brown rice")]:
        g.add((ME,pred,record))
        g.add((record,S.category,topic))
        g.add((record,S.description,Literal(text)))
    private.add((DATA.visit,P.motivatedBy,D))
    result=match(g,private)
    assert result['visible']['food']['paired']
    assert not result['confirmed']['either']
    private.add((DATA.buy,P.motivatedBy,D))
    result=match(g,private)
    assert result['confirmed']['food']['paired'] and not result['confirmed']['both']
    g.set((DATA.buy,S.category,add_topic(g,"pulses")))
    assert not match(g,private)['visible']['either']

def test_held_out_person_and_interest():
    g,private=Graph(),Graph()
    topic=add_topic(g,"documentary films")
    g.add((ME,L.hasInterest,E))
    g.add((E,L.preferenceTarget,topic))
    for record,pred,about in [(DATA.show,P.hasEvent,S.about),(DATA.buy,P.hasOnlineOrder,S.category)]:
        g.add((ME,pred,record))
        g.add((record,about,topic))
        g.add((record,S.description,Literal("Documentary")))
        private.add((record,P.motivatedBy,E))
    g.add((DATA.show,S.attendee,DATA.other))
    assert not match(g,private)['visible']['either']
    g.add((DATA.show,S.attendee,ME))
    assert match(g,private)['confirmed']['entertainment']['online_pair']
    assert not list(g.query(PREFIX+cq12.ORIGINAL.replace("@me",ME.n3())))
    g.remove((ME,P.hasOnlineOrder,DATA.buy))
    g.add((DATA.other,P.hasOnlineOrder,DATA.buy))
    assert not match(g,private)['visible']['either']

def test_generation_is_repeatable_and_keeps_motives_private():
    cfg=deepcopy(load_catalog())
    cfg['detail_probability']={k:1.0 for k in cfg['detail_probability']}
    cfg['preference_probability']=1.0
    p=SimpleNamespace(id="example",seed=42,dietary_preference="vegan",entertainment_preferences=[])
    def render():
        g,private=Graph(),Graph()
        for i in range(10):
            node=DATA[f"restaurant{i}"]
            g.add((ME,P.hasLocationVisit,node))
            g.add((node,P.visitPurpose,Literal("restaurant")))
        project(g,private,p,cfg)
        return set(g),set(private)
    observed,private=render()
    assert render()==(observed,private)
    assert private and all(pred==P.motivatedBy and obj==D for _,pred,obj in private)
    assert all(pred not in (P.hasDietaryPreference,P.motivatedBy) for _,pred,_ in observed)
    p.dietary_preference='omnivore'
    assert not render()[1]

def test_neutral_topic_is_not_evidence_of_attribution():
    cfg=deepcopy(load_catalog())
    cfg['preference_probability']=1.0
    cfg['food']=[f for f in cfg['food'] if f['topic']=='pulses']
    person=SimpleNamespace(id="example",dietary_preference="vegan")
    assert choose(person,"groceries",random.Random(1),cfg)[2] is None


def test_cq12_denominators_are_profile_based_and_independent():
    import cq12_coverage as cov
    from rdflib import RDF
    g, private = Graph(), Graph()
    private.add((ME, P.hasDietaryPreference, D))
    private.add((D, L.preferenceTarget, add_topic(private, "omnivore")))
    g.add((ME, L.hasInterest, E))
    g.add((E, RDF.type, P.EntertainmentPreference))
    g.add((E, L.preferenceTarget, add_topic(g, "classical music")))
    targets = cov.supported_targets(load_catalog())
    a = cov.eligible(ME, g, private, targets)
    assert a == {"food": False, "entertainment": True}
    private.set((D, L.preferenceTarget, add_topic(private, "vegetarian")))
    g.set((E, L.preferenceTarget, add_topic(g, "gaming")))
    b = cov.eligible(ME, g, private, targets)
    assert b == {"food": True, "entertainment": False}
    empty = cq12.score([], ME, private)
    people = {"first": cov.domain_results(a, empty), "second": cov.domain_results(b, empty)}
    assert people["first"]["12a"]["criterion_met"] is None
    assert people["second"]["12a"]["criterion_met"] is False
    for counts in cov.totals(people).values():
        assert counts["eligible"] == counts["excluded"] == 1
        assert counts["criterion_met"] == 0


def test_cq12_catalogue_requires_both_record_types():
    import cq12_coverage as cov
    cfg = deepcopy(load_catalog())
    cfg["purchases"] = {"food": "groceries"}
    assert not cov.supported_targets(cfg)["entertainment"]
    cfg["purchases"] = {"music": "music"}
    targets = cov.supported_targets(cfg)
    assert not targets["food"] and "classical music" in targets["entertainment"]
    cfg["events"] = {}
    assert not cov.supported_targets(cfg)["entertainment"]


def test_cq12_domain_rates_count_each_profile_once():
    import cq12_coverage as cov
    def case(food, entertainment):
        details = {check: {"food": {"paired": food}, "entertainment": {"paired": entertainment}}
                   for check in ("visible", "confirmed")}
        return cov.domain_results({"food": True, "entertainment": True}, details)
    groups = cov.totals({"first": case(True, True), "second": case(True, False)})
    assert groups["12a"]["criterion_met"] == 2
    assert groups["12b"]["criterion_met"] == 1
    assert groups["12a"]["eligible"] == groups["12b"]["eligible"] == 2


def test_cq12_frozen_coverage_replay():
    """Ensure the published domain results remain reproducible from the archived inputs."""
    from pathlib import Path
    import json
    import cq12_coverage as cov
    root = Path(__file__).parent / "results" / "pkg-100-social"
    if not (root / "PKG-100.nq.gz").is_file():
        pytest.skip("The external reproduction ZIP does not contain the merged graph")
    expected = json.loads((root / "cq12-by-domain.json").read_text())
    assert cov.replay(root) == expected
