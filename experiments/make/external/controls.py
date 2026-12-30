"""Audit original extractions, test the two readers with a time shift in each native format."""
from analyse import *
from prepare import load_external, load_synth, S
from rdflib import URIRef, Literal, XSD
import sys
import hashlib
def run():
 db=read(); controls=[]
 def pair(x,y):return tuple(sorted([x,y]))
 for k,d in db.items():
  j=int(k[-1]); key=json.loads((D/'manifest.json').read_text())[j-1]['public_id']
  pc=k.startswith('PC')
  evs=d['events'];timed=[e for e in evs if valid(e)]
  original={pair(x['id'],y['id']) for x,y in overlaps(timed)}
  queue=[]; audit=set()
  for e in sorted(timed,key=lambda e:e['start']):
   queue=[t for t in queue if DT.fromisoformat(t['end'])>DT.fromisoformat(e['start'])]
   audit.update(pair(e['id'],q['id']) for q in queue);queue.append(e)
  assert original==audit
  # First two timed entries with someone else on separate days, in chronological order.
  a,b=next((x,y) for x,y in itertools.combinations(timed,2) if byday(x)!=byday(y) and x['participants'] and y['participants'])
  # Reorder if needed so the shifted event still ends on the same day.
  t=DT.fromisoformat(a['end']); delta=DT.fromisoformat(b['end'])-DT.fromisoformat(b['start'])
  if (t+delta).date()!=t.date():a,b=b,a;t=DT.fromisoformat(a['end']);delta=DT.fromisoformat(b['end'])-DT.fromisoformat(b['start'])
  assert t.date()==(t+delta).date()
  target=pair(a['id'],b['id']);assert target not in original
  for label,start,should_overlap in [('overlap_5min',t-timedelta(minutes=5),True),('touching',t,False),('title_only',None,False)]:
   def transform(g):
    if pc:
     r=next(e for e in g['calendar']['events'] if e['event_id']==b['id'])
     if start:r.update(date=start.date().isoformat(),start_time=start.strftime('%H:%M'),end_time=(start+delta).strftime('%H:%M'))
     else:r['title']=r['title']+' (updated)'
    else:
     s=URIRef(b['id'])
     if start:
      g.set((s,S.startDate,Literal(start,datatype=XSD.dateTime)));g.set((s,S.endDate,Literal(start+delta,datatype=XSD.dateTime)))
     else:g.set((s,S.name,Literal(b['title']+' (updated)',lang='en')))
   mod=(load_external(key,transform) if pc else load_synth(j,transform))[0]
   assert len(mod)==len(evs)
   changed={pair(x['id'],y['id']) for x,y in overlaps(mod)}
   assert (target in changed)==should_overlap
   if label=='title_only':assert changed==original
   controls.append(dict(history=k,change=label,first=a['id'],second=b['id'],expected=should_overlap,flagged=target in changed))
  print(k,'Original overlap sets match independent sweep, controlled changes passed',flush=True)
 with open(D/'controls.csv','w') as f:w=csv.DictWriter(f,fieldnames=list(controls[0]));w.writeheader();w.writerows(controls)
if __name__=='__main__':run()
