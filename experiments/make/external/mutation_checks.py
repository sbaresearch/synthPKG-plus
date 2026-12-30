"""Inject known errors into transient copies only, keeping the six pilot graphs unchanged."""
from evaluate import *
from pyshacl import validate
shapes=Graph().parse(Path(os.environ['R'])/'ontology/shapes-venues.ttl')
def conforms(g):
 return bool(validate(g,shacl_graph=shapes,inference='none',abort_on_first=True)[0])
def subset(g,ev):
 h=Graph()
 for node in [ev,g.value(ev,S.location),*g.subjects(S.about,ev)]:
  if node is not None:
   for triple in g.triples((node,None,None)):h.add(triple)
 return h
def check(label,expected,found):
 results.append(dict(persona=j,case=label,expected_flag=expected,flagged=found))
 assert expected==found,(j,label,expected,found)
results=[]
for j in (1,2,3):
 g=per_graph(A,j)
 evs=json.load(open(A/'normalized.json'))['S'+str(j)]['events']
 evs=[e for e in evs if valid(e)]
 rec=lookup(g,evs,j,'after')
 physical=[e for e in rec if not e['remote']]
 chosen=next(e for e in physical if e['shared'])
 u=URIRef(chosen['event']); ref=g.value(u,S.location)
 h=subset(g,u)
 check('intact in-person event',False,not conforms(h))
 h.remove((u,S.location,None))
 check('missing location',True,not conforms(h))
 h=subset(g,u); h.remove((u,SP.meetingMode,None))
 check('missing mode',True,not conforms(h))
 h=subset(g,u); v=next(v for v in h.subjects(S.about,u) if (v,RDF.type,SP.LocationVisit) in h)
 h.set((v,SP.visitedPlace,URIRef('urn:other-place')))
 check('visit at wrong place',True,not conforms(h))
 h=subset(g,u);h.set((v,S.startDate,Literal(h.value(v,S.startDate).toPython()+timedelta(minutes=10))))
 check('visit at wrong time',True,not conforms(h))
 h=subset(g,u);h.remove((v,S.about,u))
 check('missing visit link',True,not conforms(h))
 virtual=next(e for e in g.subjects(SP.meetingPlatform,None))
 h=subset(g,virtual)
 check('intact online meeting',False,not conforms(h))
 h.remove((virtual,SP.meetingPlatform,None))
 check('missing structured platform',True,not conforms(h))
 # Move a real activity and its visit to the same but inappropriate location.
 # Structural checks still pass. The independent suitability rule should flag it.
 h=subset(g,u); park=URIRef('urn:incompatible-loc')
 h.add((park,RDF.type,S.Place)); h.add((park,S.name,Literal('Test pharmacy')))
 h.add((park,SP.placeType,Literal('pharmacy',datatype=XSD.string)))
 h.set((u,S.location,park));h.set((v,SP.visitedPlace,park))
 check('wrong venue type, structural check alone',False,not conforms(h))
 event=next(e for e in evs if e['id']==str(u))
 check('wrong venue type, activity check',True,lookup(h,[event],j,'mutation')[0]['compatible'] is False)
 a,b=next((x,y) for x,y in zip(physical,physical[1:]) if x['start'][:10]==y['start'][:10] and x['venue_id']!=y['venue_id'])
 for mins,risk in [(5,True),(30,False),(60,False)]:
  shifted=dict(b,start=(DT.fromisoformat(a['end'])+timedelta(minutes=mins)).isoformat())
  check(f'transfer gap {mins} min, 30 min screen',risk,not pairs([a,shifted])[0]['passes_30min'])
 if j==2:
  event=next(e for e in evs if e['title']=='Lecture' and e['start'].startswith('2026-03-02'))
  dest=g.value(URIRef(event['id']),S.location)
  ar=next(v for v in g.subjects(SP.visitedPlace,dest) if str(g.value(v,SP.visitPurpose))=='commute_arrive' and str(g.value(v,S.startDate)).startswith('2026-03-02'))
  g.set((ar,S.startDate,Literal(DT.fromisoformat(event['start'])+timedelta(minutes=1))))
  check('campus arrival after class begins',True,lookup(g,[event],j,'mutation')[0]['campus_arrival'] is False)
write('mutation-checks.csv',results)
print(len(results),'checks',sum(r['expected_flag'] for r in results),'positive',sum(not r['expected_flag'] for r in results),'negative')
