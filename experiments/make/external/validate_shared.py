"""Audit the shared pilot calendar projection and recorded model usage, offline."""
from pathlib import Path
import csv, json, itertools, collections, sys
from datetime import datetime
import rdflib as rdf
from pyshacl import validate
src=out=Path(__file__).resolve().parent
sys.path.insert(0,str(src))
import prepare
S=rdf.Namespace('https://schema.org/')
SH=rdf.Namespace('http://www.w3.org/ns/shacl#')
shapes=rdf.Graph().parse(out/'calendar-shapes.ttl')
def save(rows,name):
    with (out/name).open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
def graph(entries):
    g=rdf.Graph()
    for i,e in enumerate(entries):
        n=rdf.URIRef(f'urn:entry:{i}')
        g.add((n,rdf.RDF.type,S.Event))
        for key,p in [('id',S.identifier),('title',S.name),('start',S.startDate),('end',S.endDate)]:
            if not e.get(key):continue
            val=rdf.Literal(datetime.fromisoformat(e[key])) if key in ['start','end'] else rdf.Literal(e[key],datatype=rdf.XSD.string)
            g.add((n,p,val))
    return g
def check(entries):
    valid,rep,_=validate(graph(entries),shacl_graph=shapes,inference='none')
    count=len(set(rep.subjects(rdf.RDF.type,SH.ValidationResult)))
    assert valid==(count==0)
    return count
def timed(e):
    return bool(e['end'] and datetime.fromisoformat(e['end'])>datetime.fromisoformat(e['start']))
data=json.loads((src/'normalized.json').read_text())
rows=[]
for spec in json.loads((src/'manifest.json').read_text()):
    j=spec['id']
    for name,loader in [('S'+str(j),lambda:prepare.load_synth(j)),('PC'+str(j),lambda:prepare.load_external(spec['public_id']))]:
        ev=sorted(loader()[0],key=lambda e:(e['start'],e['id']))
        assert ev==data[name]['events']
        assert len({e['id'] for e in ev})==len(ev)
        errors=check(ev)
        shared=[e for e in ev if e['participants'] and timed(e)]
        pairs=[(e,f) for e,f in itertools.combinations(shared,2) if e['start'][:10]==f['start'][:10]]
        flags=sum(max(datetime.fromisoformat(x['start']) for x in pair)<min(datetime.fromisoformat(x['end']) for x in pair) for pair in pairs)
        e=shared[0]
        for k,v in [('title',''),('id',''),('start',''),('end',e['start'])]:
            assert check([{**e,k:v}])>=1
        assert check([{**e,'end':''}])==0
        row=dict(history=name,entries=len(ev),violations=errors,no_end=sum(not e['end'] for e in ev),shared_timed=len(shared),pairs=len(pairs),overlaps=flags)
        print(row);rows.append(row)
save(rows,'shared-calendar.csv')
