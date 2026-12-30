from datetime import datetime,timedelta
from pathlib import Path
import yaml
import pytest
from cohort_design import sample, read
from cohort_link import overlaps, choose, emit, query, NG, P, S
from privpkg.generator.health import _appointment_fits
from rdflib import Literal, URIRef

CFG=Path(__file__).parent/"config/pkg-100.yaml"


def test_clinic_time_both_orders():
    base=datetime(2024,1,1,9)
    t=lambda m: base+timedelta(minutes=m)
    gap=timedelta(minutes=20)
    stops=[(t(60),t(90),"a")]
    assert _appointment_fits(stops,t(90),t(110),"a",gap)
    assert not _appointment_fits(stops,t(105),t(125),"b",gap)
    assert _appointment_fits(stops,t(110),t(130),"b",gap)
    assert not _appointment_fits(stops,t(10),t(41),"b",gap)
    assert _appointment_fits(stops,t(10),t(40),"b",gap)
    assert not _appointment_fits(stops,t(59),t(70),"a",gap)


def test_sampling_is_configurable(tmp_path):
    cfg=read(CFG)
    cfg["strata"]=[dict(count=2,profile="student")]
    cfg["settings_from"]=str(CFG.with_name("longitudinal.yaml"))
    for rule in cfg["changes"]+cfg["periods"]:
        rule["probability"]=0
    path=tmp_path/"config.yaml"
    path.write_text(yaml.safe_dump(cfg))
    data,notes=sample(path)
    assert sample(path)==(data,notes)
    assert len(data["profiles"])==2 and all(not r["changes"] and not r["periods"] for r in data["profiles"])
    cfg["periods"][0]["probability"]=1
    path.write_text(yaml.safe_dump(cfg))
    updated,_=sample(path)
    assert [r["seed"] for r in updated["profiles"]]==[r["seed"] for r in data["profiles"]]
    assert all(len(r["periods"])==1 for r in updated["profiles"])
    cfg["periods"][0]["probability"]=1.01
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(ValueError):
        sample(path)


def test_shared_meeting_uses_dates_and_both_calendars():
    from collections import defaultdict
    def profile(key, employer):
        return dict(id=key,uri="https://example.org/"+key,end="2025-12-31",
                    contexts=[dict(start="2025-01-01", employer=employer,change="initial")])
    a,b=profile("first","Office"),profile("second","Office")
    b["contexts"].append(dict(start="2025-03-01",employer="Elsewhere",change="job_change"))
    assert list(overlaps(a,b))[0][-1].isoformat()=="2025-02-28"
    def event(m):
        start=datetime(2025,m,3,11)
        return URIRef("https://example.org/e"+str(m)),start,start+timedelta(hours=1)
    schedules={p["id"]:dict(candidates=[],busy=defaultdict(list),away=set()) for p in (a,b)}
    schedules["first"]["candidates"]=[event(m) for m in (1,2,3)]
    ev,left,right=event(1)
    schedules["second"]["busy"][left.date()].append((left,right))
    ledger,rows=choose([a,b],schedules,11,3)
    assert len(rows)==1 and rows[0]["event"]==str(event(2)[0])
    ds=emit([a,b],rows)
    g=ds.graph(NG["observed_pkg"])
    ev,left,right=event(2)
    host,guest=URIRef(a["uri"]),URIRef(b["uri"])
    g.add((host,P.hasEvent,ev))
    g.add((ev,S.attendee,host))
    g.add((ev,S.startDate,Literal(left)))
    q=query(host,guest,left.isoformat())
    assert len(list(g.query(q)))==1
    g.remove((guest,P.hasEvent,ev))
    assert not list(g.query(q))
