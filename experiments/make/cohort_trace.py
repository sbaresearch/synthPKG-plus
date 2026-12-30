"""Audit private source links directly, independently of the visible CQ12 SPARQL query."""
import argparse
from pathlib import Path
import collections,json,hashlib
from concurrent.futures import ProcessPoolExecutor
P=b'<https://w3id.org/synthpkg/'
L=b'<https://w3id.org/llm-persona#'
S=b'<https://schema.org/'
OBS=P+b'graph/observed_pkg>'
PRIV=P+b'graph/private_truth>'
ints=L+b'hasInterest>'
target=L+b'preferenceTarget>'
diet=P+b'hasDietaryPreference>'
mot=P+b'motivatedBy>'
ab=S+b'about>'
event=P+b'hasEvent>'
visit=P+b'hasLocationVisit>'
order=P+b'hasOnlineOrder>'
trans=P+b'hasTransaction>'
att=S+b'attendee>'
keys={ints,target,diet,mot,ab,event,visit,order,trans,att}
def collect(path):
 plan=json.loads((path.parent/'plan.json').read_text())
 me=b'<'+plan['uri'].encode()+b'>'
 r=collections.defaultdict(set)
 raw=path.read_bytes()
 assert hashlib.sha256(raw).hexdigest()==json.loads((path.parent/'receipt.json').read_text())['sha256']
 for line in raw.splitlines():
  s,p,rest=line.split(b' ',2)
  if p not in keys:continue
  o,g,_=rest.rsplit(b' ',2)
  if g in (OBS,PRIV):
   r[(g,p)].add((s,o))
 def nodes(p,g=OBS):return {o for s,o in r[g,p] if s==me}
 a=nodes(ints)
 pvt=nodes(diet,PRIV)
 topics={o for s,o in r[OBS,target] if s in a}
 events=nodes(event)
 visits=nodes(visit)
 attendance={s for s,o in r[OBS,att] if o==me}
 orders=nodes(order)
 tx=nodes(trans)
 facts={'observed_interests':len(a),'observed_topics':len(topics),'private_diet':len(pvt),'observed_diet':len(nodes(diet)),
 'event_about_topic':sum(1 for s,o in r[OBS,ab] if s in attendance and o in topics),
 'order_about_event':sum(1 for s,o in r[OBS,ab] if s in orders and o in attendance),
 'transaction_about_event':sum(1 for s,o in r[OBS,ab] if s in tx and o in attendance),
 'observed_motivatedBy':len(r[OBS,mot]),'orders':len(orders),'tx':len(tx)}
 for label,prefs in [('diet',pvt),('ent',a)]:
  sources={}
  for k,records in [('orders',orders),('tx',tx),('events',events),('visits',visits)]:
   pairs={(s,o) for s,o in r[PRIV,mot] if o in prefs and s in records}
   facts[label+'_'+k]=len(pairs)
   sources[k]={o for s,o in pairs}
  facts[label+'_same_preference_purchase_and_event']=len((sources['orders']|sources['tx'])&sources['events'])
  facts[label+'_same_preference_purchase_and_activity_or_visit']=len((sources['orders']|sources['tx'])&(sources['events']|sources['visits']))
 diet_topics={o for s,o in r[PRIV,target] if s in pvt}
 facts['diet_targets']=[x.decode().split('/topic_')[-1].rsplit('_',1)[0] for x in sorted(diet_topics)]
 assert not facts['observed_diet'] and not facts['observed_motivatedBy']
 return facts

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("root",type=Path)
 parser.add_argument("dest",type=Path)
 parser.add_argument("--workers",type=int,default=2)
 args=parser.parse_args()
 files=sorted(args.root.glob("long*/history.nq"))
 with ProcessPoolExecutor(args.workers) as pool:
  rows={p.parent.name:r for p,r in zip(files,pool.map(collect,files))}
 assert len(rows)==100
 args.dest.write_text(json.dumps(rows,sort_keys=True,indent=2))
 for key in next(iter(rows.values())):
  if key=='diet_targets':
   print(collections.Counter(x for r in rows.values() for x in r[key]))
  else:
   print(key, sum(r[key]>0 for r in rows.values()),sum(r[key] for r in rows.values()))
