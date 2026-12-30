"""Small independent schedules and an offline integration check."""
from datetime import datetime, date
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from rdflib import RDF, URIRef
from privpkg.config.generation_config import DEFAULT_GEN_CONFIG as cfg
from privpkg.generator.venues import Agenda, Stop, day_legs, transfer
from privpkg.generator.places import PlaceRef
from privpkg.namespaces import PRIVPKG as SP, SCHEMA as S
from privpkg.projections import calendar, commute, education
from tests.test_social_routines import individual
from privpkg.generator.social_routines import history_options
from tests.grounding_helpers import state_for
from dataclasses import replace

pytestmark = pytest.mark.no_osm
P = SimpleNamespace(generation_config=cfg, country_code="US", commute_duration_s=None)
DAY = date(2026,3,2)
def dt(hour,minute=0):
    return datetime(2026,3,2,hour,minute)
def place(kind,key):
    return PlaceRef(key,URIRef("urn:"+key),key,kind)
HOME=place("home","residence")
CAMPUS=place("university","campus")
PARK=place("park","park")
CENTRE=place("community_centre","centre")

def test_transfer_time_and_same_site():
    a = Agenda(P,[HOME,CAMPUS,PARK])
    a.add(Stop(dt(9),dt(10),CAMPUS))
    assert a.fits(dt(10),dt(11),CAMPUS)
    assert not a.fits(dt(10,10),dt(11),PARK)
    assert a.fits(dt(10,30),dt(11),PARK)

def test_call_interrupts_available_journey_time():
    a = Agenda(P,[HOME,CAMPUS,PARK])
    a.add(Stop(dt(9),dt(10),CAMPUS))
    a.add(Stop(dt(10,20),dt(10,40),None))
    assert not a.fits(dt(11),dt(12),PARK)
    assert a.fits(dt(11,10),dt(12),PARK)

def test_opening_hours():
    a = Agenda(P,[HOME,CENTRE])
    assert not a.fits(dt(20,30),dt(21,30),CENTRE)
    assert a.fits(dt(18),dt(19),CENTRE)

def test_route_estimate_and_measured_commute():
    far = replace(PARK,lat=41.87,lon=-87.63)
    near = replace(CAMPUS,lat=41.88,lon=-87.63)
    assert transfer(P,near,far)<transfer(P,near,replace(far,lat=42.2))
    p = SimpleNamespace(generation_config=cfg,commute_duration_s=1620)
    assert transfer(p,HOME,place("workplace","job")).total_seconds()==1620

def test_virtual_only_does_not_create_journey():
    assert day_legs(P,DAY,[Stop(dt(9),dt(10),None)],HOME)==[]

def test_projection_order_does_not_change_venues():
    p=individual()
    p=replace(p,generation_config=history_options(p.generation_config,routines=True,persistent=True,venues=True))
    state,kb=state_for(p)
    mods=[calendar,commute,education]
    before=[m.project(state,kb).observed for m in mods]
    after=[m.project(state,kb).observed for m in reversed(mods)]
    assert all(set(a)==set(b) for a,b in zip(before,reversed(after)))
    cal,mob,_=before
    assert any(cal.subjects(SP.meetingPlatform,None))
    for e in cal.subjects(SP.meetingMode,None):
        if str(cal.value(e,SP.meetingMode))=='virtual':
            assert cal.value(e,SP.meetingPlatform) and not cal.value(e,S.location)
        elif cal.value(e,S.location):
            assert any(mob.value(v,SP.visitedPlace)==cal.value(e,S.location)
                       for v in mob.subjects(S.about,e))

def test_cli_propagates_venue_flag(monkeypatch, tmp_path):
    import sys
    from privpkg import cli
    monkeypatch.setattr(sys,"argv",["synthpkg","generate","--seed","6253","--no-llm","-n","1",
                                    "-o",str(tmp_path),"--locale","US","--venue-aware"])
    with patch("privpkg.generator.personas._osm_grounded_locations",return_value=(None,None,{})), \
         patch("privpkg.generator.main.generate") as generate:
        cli.main()
        assert generate.call_args.kwargs["personas"][0].generation_config.calendar["venue_aware"]
