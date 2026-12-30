"""Audit the observable histories without calling the generator's venue or scheduling code."""
from pathlib import Path
import os,json,re,csv
from collections import Counter,defaultdict
from datetime import datetime as DT,timedelta
from rdflib import Graph, RDF, URIRef, Literal, XSD
from rdflib.compare import isomorphic
from prepare import S,SP
from analyse import valid, overlaps
A=Path(os.environ['A']);B=Path(os.environ['B']);O=Path(os.environ['O'])
def write(name,items):
 with (O/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=items[0]);w.writeheader();w.writerows(items)
def same(e):return (e['start'],e['end'],e['title'],tuple(e['participants']))
def per_graph(source,j):
 g=Graph()
 for name in ['observed_pkg','background_kg']:g.parse(source/f'S{j}/{name}.ttl')
 return g
def acceptable(title,kind):
 # Independent case rubric using the activity, not the eventCategory assigned by the generator.
 for rx,kinds in [
  ('lecture|seminar|lab tutorial|supervisor meeting|study group',{'university','library','campus'}),
  ('family dinner',{'home','restaurant'}),('game night',{'home','club','cafe'}),
  ('community meetup',{'community_centre','club','library','cafe'}),
  ('book club',{'library','club','home','cafe','community_centre'}),
  ('walk in the park',{'park'}),('gym session',{'gym'}),('library visit',{'library'}),
  ('cardiology',{'clinic'}),('business review|sales pipeline|team sync|job scheduling|order review|quote consultation|onboarding',{'workplace','client_site','coworking'})]:
  if re.search(rx,title,re.I):return kind in kinds
 return None
def lookup(g,evs,j,version):
 val=lambda a,p:g.value(a,p) if a else None
 visits=defaultdict(list); arrival=defaultdict(list); depart=defaultdict(list)
 places=set(g.objects(None,S.workLocation))
 for v in g.subjects(RDF.type,SP.LocationVisit):
  dt=val(v,S.startDate)
  if not dt or not str(dt).startswith('2026-03-'):continue
  t=dt.toPython(); dest=val(v,SP.visitedPlace); purpose=str(val(v,SP.visitPurpose))
  for act in g.objects(v,S.about):visits[act].append((t,val(v,S.endDate),dest))
  if purpose in ('commute_arrive','travel_arrive'):arrival[dest,t.date()].append(t)
  if purpose in ('commute_depart','travel_depart'):depart[dest,t.date()].append(t)
 campuses=set(x for x,q in g.subject_objects(SP.placeType) if str(q)=='university')
 out=[]
 for e in evs:
  if not valid(e):continue
  u=URIRef(e['id']); t=DT.fromisoformat(e['start']); end=DT.fromisoformat(e['end'])
  remote=e['mode']=='virtual'
  dest=val(u,S.location); place=str(val(dest,S.name) or '')
  kind='workplace' if dest in places else str(val(dest,SP.placeType) or '')
  platform=str(val(u,SP.meetingPlatform) or '')
  tag=re.search(r'\((MS Teams|Zoom|Google Meet|Webex|Microsoft Teams)\)',e['title'])
  modality=platform or (tag.group(1) if tag else '')
  available=bool(modality if remote else place)
  compat=None if not available else (bool(tag and tag.group(1)==modality and not dest) if remote else acceptable(e['title'],kind))
  evidence=any(t==a and b and end==b.toPython() and c==dest for a,b,c in visits[u])
  education=bool(re.search('lecture|lab tutorial|supervisor meeting|seminar|study group',e['title'],re.I))
  active=[ph for ph in g.subjects(RDF.type,SP.EducationPhase) if (str(val(ph,S.startDate))<=str(t.date()) and (not val(ph,S.endDate) or str(val(ph,S.endDate))>str(t.date())))]
  same_provider=bool(dest and any(dest==val(ph,S.location)==val(val(ph,SP.agent),S.location) for ph in active))
  # A separate, weaker check tolerates an absent event venue for the student:
  # is there evidence of attending *any* campus for this interval?
  def attended(v):
   return any(a<=t and not any(a<d<end for d in depart[v,t.date()]) for a in arrival[v,t.date()])
  present=any(attended(c) for c in campuses) if education and not remote else None
  away=bool(not remote and kind in ('university','workplace','client_site'))
  out.append(dict(version=version,persona=j,event=str(u),title=e['title'],start=e['start'],end=e['end'],
    shared=bool(e['participants']),remote=remote,venue=place,venue_id=str(dest or ''),kind=kind,platform=platform,
    covered=available,compatible=compat,visit_match=evidence if not remote else None,
    campus_arrival=present,education_link=same_provider if present is not None else None,
    site_arrival=attended(dest) if away else None))
 return out

def pairs(records):
 items=[]
 for a,b in zip(records,records[1:]):
  if a['start'][:10]!=b['start'][:10]:continue
  gap=(DT.fromisoformat(b['start'])-DT.fromisoformat(a['end'])).total_seconds()/60
  same_site=None if not (a['venue_id'] and b['venue_id']) else a['venue_id']==b['venue_id']
  items.append(dict(version=a['version'],persona=a['persona'],from_event=a['title'],to_event=b['title'],date=a['start'][:10],
                   from_place=a['venue'],to_place=b['venue'],gap_minutes=gap,same_site=same_site,
                   **{f'passes_{m}min':None if same_site is None else gap>=(0 if same_site else m) for m in (15,30,45)}))
 return items

def summarize(version,rr,pp):
 values=dict(version=version,events=len(rr),physical=sum(not e['remote'] for e in rr),remote=sum(e['remote'] for e in rr),structured_channels=sum(bool(e['platform']) for e in rr))
 for k in ['covered','compatible','visit_match','campus_arrival','education_link','site_arrival']:
  for label,pred in [('yes',True),('no',False)]:values[k+'_'+label]=sum(r[k] is pred for r in rr)
 values.update(physical_pairs=len(pp),known_pairs=sum(p['same_site']!=None for p in pp),different_pairs=sum(p['same_site'] is False for p in pp))
 for m in (15,30,45):
  values[f'flags_{m}']=sum(r[f'passes_{m}min'] is False for r in pp)
 return values

def main():
 assert (A/'manifest.json').read_bytes()==(B/'manifest.json').read_bytes()
 d1,d2=[json.loads((x/'normalized.json').read_text()) for x in (B,A)]
 allr=[]; allp=[]; summary=[]
 for j in (1,2,3):
  if 'PC'+str(j) in d1:assert d1['PC'+str(j)]==d2['PC'+str(j)]
  assert isomorphic(*(Graph().parse(d/f'S{j}/persona_001/persona_card.ttl') for d in (B,A)))
  k='S'+str(j)
  old,new=[d[k]['events'] for d in (d1,d2)]
  co=Counter(same(e) for e in old if valid(e) and e['participants'])
  cn=Counter(same(e) for e in new if valid(e) and e['participants'])
  assert not co-cn, co-cn
  print('Extra',j,[(x[0],x[2]) for x in cn-co])
  for version,source,evs in [('before',B,old),('after',A,new)]:
   rr=lookup(per_graph(source,j),evs,j,version)
   for e in rr:e['matched']=any(e['title']==key[2] and e['start']==key[0] and e['end']==key[1] for key in co)
   allr.extend(rr)
   for scope in ('all','shared','matched'):
    pick=[e for e in rr if not e['remote'] and (scope=='all' or e[scope])]
    for p in pairs(pick):allp.append(dict(scope=scope,**p))
 for scope in ('matched','shared','all'):
  for version in ('before','after'):
   rr=[r for r in allr if r['version']==version and (scope=='all' or r[scope])]
   pp=[p for p in allp if p['scope']==scope and p['version']==version]
   summary.append(dict(scope=scope,**summarize(version,rr,pp)))
   for j in (1,2,3):
    summary.append(dict(scope=scope+'-S'+str(j),**summarize(version,[r for r in rr if r['persona']==j],[p for p in pp if p['persona']==j])))
 write('event-audit.csv',allr); write('transitions.csv',allp); write('metrics.csv',summary)
 for row in summary:
  if '-' not in row['scope']:print(row)
 print('Anomalies',[(r['title'],r['venue'],r['kind']) for r in allr if r['version']=='after' and (not r['compatible'] or r['visit_match'] is False or r['site_arrival'] is False)][:15])
if __name__=='__main__':main()
