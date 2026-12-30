"""Build the visible longitudinal evidence and keep the record map separate."""
import hashlib
import json
import random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile

from rdflib import Dataset, RDF
from rdflib.namespace import FOAF
from longitudinal_audit import NG, LLMP, S, P, THREAD, stamp


def extract(source, folder):
    folder.mkdir(exist_ok=True, parents=True)
    with ZipFile(source) as z:
        for i in range(1,7):
            hid = f"long{i:02}"
            spec = json.loads(z.read(hid+"/design.json"))
            raw = z.read(hid+"/history.nq")
            assert hashlib.sha256(raw).hexdigest() == spec["variants"]["history"]["sha256"]
            ds = Dataset()
            ds.parse(data=raw.decode(), format="nquads")
            g = ds.graph(NG["observed_pkg"])
            assert len(g) == spec["variants"]["history"]["observed"]
            me, = g.subjects(RDF.type, LLMP.LLMPersona)
            def value(n,k):
                return str(g.value(n,k) or "") if n else ""
            def name(n):
                return value(n,S.name) or value(n,FOAF.name)
            def place(n):
                return " · ".join(dict.fromkeys(x for x in (name(n),value(n,S.addressLocality)) if x))
            rows=[]
            for typ in (S.Event, THREAD, P.Transaction, P.UtilityBill, P.LocationVisit):
                for n in sorted(set(g.subjects(RDF.type,typ)),key=str):
                    d=stamp(g,n)
                    if not d: continue
                    a=value(n,S.startDate) or value(n,S.orderDate) or value(n,S.dateCreated) or d
                    b=value(n,S.endDate)
                    tags=[]
                    category=''
                    contacts=[]
                    if typ==S.Event:
                        if value(n,P.kind)=='commute':
                            # Display the original visit, not a second invented appointment.
                            continue
                        category=value(n,P.eventCategory) if value(n,P.meetingMode) else 'other'
                        category=category or 'other'
                        contacts=sorted(str(x) for x in set(g.objects(n,S.attendee))-{me})
                        peers=sorted(name(x) for x in set(g.objects(n,S.attendee))-{me} if name(x))
                        tags=[name(n),value(n,P.meetingMode),place(g.value(n,S.location)),', '.join(peers)]
                    elif typ==P.LocationVisit:
                        purpose=value(n,P.visitPurpose)
                        if purpose not in ('commute_depart','commute_arrive'):continue
                        category='departure' if purpose.endswith('depart') else 'arrival'
                        tags=[place(g.value(n,P.visitedPlace))]
                        b=''
                    elif typ==THREAD:
                        category='email'
                        sender=g.value(n,S.sender)
                        if sender and sender!=me: contacts=[str(sender)]
                        tags=[value(n,P.emailCategory),name(n),name(sender)]
                    else:
                        category=value(n,P.transactionCategory if typ==P.Transaction else P.utilityCategory)
                        if category not in ('salary','pension','scholarship','rent','housing_costs'):continue
                        tags=[name(n),value(n,S.price)+' '+value(n,S.priceCurrency),name(g.value(n,S.sender))]
                    rows.append(dict(day=d,at=a,until=b,kind=category,parts=tags,contacts=contacts,uri=str(n)))
            rows.sort(key=lambda r:(r["at"],r["uri"]))
            print(hid, len(g), Counter(r['kind'] for r in rows),flush=True)
            out=dict(spec=spec,rows=rows)
            (folder/(hid+'.json')).write_text(json.dumps(out,ensure_ascii=False))
            del g,ds


if __name__=="__main__":
    import sys
    extract(Path(sys.argv[1]),Path(sys.argv[2]))

def build_long(folder):
    people, mapping = {}, {}
    pool = sorted(folder.glob('long??.json'))
    assert len(pool)==6
    random.Random(43610).shuffle(pool)
    for i, file in enumerate(pool,1):
        person = f"L{i}"
        data=json.loads(file.read_text())
        spec=data["spec"]
        anchors=[date.fromisoformat(x[0]) for x in spec["changes"]]
        start,end=map(date.fromisoformat,(spec["start"],spec["end"]))
        # An independently drawn date, with 8 weeks of clearance from each transition.
        possible=[start+timedelta(days=n) for n in range(28,(end-start).days-26)
                  if min(abs((start+timedelta(days=n)-d).days) for d in anchors)>=56]
        stable=random.Random(23600+int(file.stem[-2:])).choice(possible)
        cues=[('move','Move'),('job_change','Change of employer'),('retire','Retirement'),('start_job','From study to employment')]
        periods=[]
        for c in spec['contexts']:
            desc=' · '.join(str(v) for v in (c["home"],c["tenure"],c['job'],c.get('employer'),c.get('work_mode')) if v)
            if c["work_mode"]!='remote' and c["template"]!='retiree':
                desc+=f' · {c["minutes"]} min to work or campus'
            periods.append([c['start'],desc])
        points=[(a,dict(cues)[b]) for a,b,_ in spec["changes"]]+[(str(stable),'Stable circumstances')]
        windows=[]
        for j,(pivot,what) in enumerate(sorted(points),1):
            dt=date.fromisoformat(pivot)
            windows.append(dict(id=f"{person}-{j}",pivot=pivot,what=what,
                                begin=str(dt-timedelta(days=28)),end=str(dt+timedelta(days=27))))
        key,contacts,rows={},{},[]
        for n,r in enumerate(data['rows'],1):
            cid=f"R{n}"
            key[cid]=r['uri']
            people_ids=[contacts.setdefault(x,len(contacts)+1) for x in r["contacts"]]
            desc=' · '.join(str(t).replace('in_person','in person') for t in r['parts'] if t)
            rows.append([cid,r["day"],r["at"][11:16],r['until'][11:16],r['kind'],desc,people_ids])
        people[person]=dict(age=spec["age"],country=spec["country"],periods=periods,rows=rows,windows=windows)
        mapping[person]=dict(source=file.stem,records=key,windows=windows)
    return people,mapping
