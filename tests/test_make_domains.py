"""Checks of the SynthPKG+ domain registry, private facts and conditional participation."""
from datetime import date
from types import SimpleNamespace
from rdflib import RDF
from privpkg.domain_check import check_domains
from privpkg.domains import ADDITIONAL_DOMAINS, BASE_DOMAINS, DOMAIN_NAMES
from privpkg.generator.phases import HousingPhaseData, LeisurePeriod, LifePlan
from privpkg.namespaces import PRIVPKG as SP, SCHEMA as S
from privpkg.projections import PROJECTIONS


def fixture(plan):
    return SimpleNamespace(persona=SimpleNamespace(id="domain_fixture"),
                           backbone=SimpleNamespace(life_plan=plan))


def test_coverage_and_separation():
    assert len(BASE_DOMAINS) == 10 and len(ADDITIONAL_DOMAINS) == 7
    assert len(set(DOMAIN_NAMES)) == 17 and "core" not in DOMAIN_NAMES
    report = check_domains()
    assert report["active_across_profiles"] == list(DOMAIN_NAMES)
    assert report["active_counts"] == {"student": 13, "parent_caregiver": 12, "retiree": 16}
    assert all(v["reverse_order_equal"] and v["observed_shapes"] and v["observed_period_shapes"]
               for v in report["profiles"].values())


def test_leaving_a_club_does_not_end_the_hobby():
    start, end = date(2024, 1, 1), date(2025, 6, 30)
    state = fixture(LifePlan(hobbies=(LeisurePeriod("Rowing", start),),
                             memberships=(LeisurePeriod("Rowing club", start, end),)))
    graph = PROJECTIONS["clubs"](state, None).observed + PROJECTIONS["hobbies"](state, None).observed
    hobby = graph.value(None, RDF.type, SP.HobbyPeriod)
    club = graph.value(None, RDF.type, SP.ClubMembership)
    assert hobby is not None and club is not None and hobby != club
    assert graph.value(club, S.endDate).toPython() == end
    assert graph.value(hobby, S.endDate) is None


def test_relocation_does_not_imply_sale_or_ownership_of_a_rental():
    plan = LifePlan(housing_phases=[
        HousingPhaseData("Linz", "owned", date(2023, 1, 1), date(2025, 2, 28)),
        HousingPhaseData("Wels", "rental", date(2025, 3, 1), None)])
    state = fixture(plan)
    graph = PROJECTIONS["housing"](state, None).observed + PROJECTIONS["asset_ownership"](state, None).observed
    title, = graph.subjects(RDF.type, SP.Ownership)
    asset = graph.value(title, SP.asset)
    assert graph.value(title, S.endDate) is None
    assert str(graph.value(asset, S.addressLocality)) == "Linz"
    assert len(set(graph.subjects(RDF.type, SP.HousingPhase))) == 2
