import os,json,re,csv,random,statistics,itertools,html
from pathlib import Path
from collections import Counter
from datetime import datetime as DT,timedelta
from rdflib import Graph,URIRef,Namespace
from rdflib.namespace import FOAF
A,Q=map(lambda k:Path(os.environ[k]),('A','Q'))
db=json.loads((A/'normalized.json').read_text())
S=Namespace("https://schema.org/")
def write(name,rows):
 with open(Q/name,'w') as f:
  wr=csv.DictWriter(f,fieldnames=rows[0]);wr.writeheader();wr.writerows(rows)
def norm(s):return ' '.join(s.casefold().split())
def day(e):return int(e['start'][8:10])
def valid(e):return e['end'] and e['end']>e['start']
def frac(a):return sum(a)/len(a) if a else None
def pct(x):return round(x*100,1) if x is not None else ''
def contact(s,e,d):
 return s['contact'] in e['participants'] and d<=int(s['date'][8:])<=d+2
history=[]; tracked=[]; review=[]; source={}; session_results=[]
profiles={'S1':'28 · HVAC technician · Atlanta','S2':'18 · Undergraduate student · Chicago','S3':'62 · Regional sales director · Boston','PC1':'28 · Heavy equipment operator · Denver','PC2':'18 · Outside the workforce · Boston','PC3':'62 · Insurance sales agent · Springtown'}
for k,vs in db.items():
 ev=[e for e in vs['events'] if valid(e) and e['participants']]
 titles=Counter(norm(e['title']) for e in ev)
 pairs=list(itertools.combinations(ev,2))
 def weekly(x,y):
  return (day(y)-day(x))%7==0 and day(y)>day(x) and x['start'][11:16]==y['start'][11:16]
 tups=dict(history=k,shared=len(ev),unique_titles=len(titles),same_title_pairs=sum(norm(x['title'])==norm(y['title']) for x,y in pairs),all_pairs=len(pairs),matched_weekly=sum(weekly(x,y) and norm(x['title'])==norm(y['title']) for x,y in pairs),nonweekly_title_matches=sum(not weekly(x,y) and norm(x['title'])==norm(y['title']) for x,y in pairs),other_pairs=sum(not weekly(x,y) for x,y in pairs))
 history.append(tups)
 for label in (['nonfiller','all'] if k.startswith('PC') else ['all']):
  sess=[s for s in vs['sessions'] if s['contact'] and (label=='all' or s['kind']!='filler_sessions')]
  rates=[]
  for e in ev:
   d=day(e)
   if d>26:continue
   ctrl=[i for i in range(1,27) if (i-d)%7==0 and i!=d]
   actual=any(contact(s,e,d) for s in sess)
   ref=frac([any(contact(s,e,i) for s in sess) for i in ctrl])
   rates.append((actual,ref))
   tracked.append(dict(history=k,records=label,event_id=e['id'],day=d,observed=int(actual),control=round(ref,6)))
  observed,ctrl=map(frac,zip(*rates))
  session_results.append(dict(history=k,records=label,eligible_events=len(rates),same_contact=sum(i for i,_ in rates),actual_pct=pct(observed),weekday_control_pct=pct(ctrl),difference_pp=pct(observed-ctrl)))
 if k.startswith('S'):
  g=Graph()
  for f in ('observed_pkg.ttl','background_kg.ttl'):g.parse(A/k/f)
  for e in vs['events']:
   if e['location']:e['location']=str(g.value(URIRef(e['location']),S.name) or '')
   if e['mode']=='virtual':
    e['location']=str(g.value(URIRef(e['id']),Namespace('https://w3id.org/synthpkg/').meetingPlatform) or 'Online')
   e['participants']=[str(g.value(URIRef(p),FOAF.name) or 'Participant') for p in e['participants']]
write('title-audit.csv',history);write('contact-timing.csv',session_results);write('contact-opportunities.csv',tracked)
for pref in ['S','PC']:
 h=[r for r in history if r['history'].startswith(pref)]
 print(pref,{key:sum(r[key] for r in h) for key in h[0] if key!='history'})
 for label in ('all','nonfiller'):
  a=[r for r in tracked if r['history'].startswith(pref) and r['records']==label]
  if a:print(label,len(a),sum(r['observed'] for r in a),pct(frac([r['observed'] for r in a])),pct(frac([r['control'] for r in a])))
# Select two non-overlapping date-matched vignettes per pair without consulting the outcome scores.
def window(k,start):
 return [e for e in db[k]['events'] if valid(e) and start<=day(e)<start+3]
rng=random.Random(342027)
cases=[]
for j in (1,2,3):
 for half in [1,15]:
  candidates=[]
  for day0 in range(half,half+12):
   h1,h2=[window(pre+str(j),day0) for pre in ('PC','S')]
   if min(len(h1),len(h2))>=2 and all(any(e['participants'] for e in v) for v in (h1,h2)):
    candidates.append((abs(len(h1)-len(h2)),rng.random(),day0))
  assert candidates
  day0=min(candidates)[2]
  for pre in ('S','PC'):
   k=pre+str(j)
   v=window(k,day0)
   cases.append((k,day0,v))
rng.shuffle(cases)
keys=[]; items=[]
def esc(s):return html.escape(str(s))
for n,(k,start,events) in enumerate(cases,1):
 cid=f'V{n:02d}'
 keys.append(dict(case=cid,history=k,pair=k[-1],start=f'2026-03-{start:02d}',events=len(events)))
 text=''
 for i in range(start,start+3):
  text+='<h3>'+DT(2026,3,i).strftime('%A, %d March')+'</h3>'
  ev=[e for e in events if day(e)==i]
  if not ev:text+='<p class="none">No timed calendar entries shown.</p>'
  for e in ev:
   title=re.sub(r' \((?:Zoom|MS Teams|Google Meet|Webex)\)$','',e['title'])
   text+='<div class="event"><time>'+e['start'][11:16]+'–'+e['end'][11:16]+'</time><div><strong>'+esc(title)+'</strong><div class="muted">'+esc(e['location'] or 'Venue unspecified')+' · '+esc(', '.join(e['participants']) or 'No other participant listed')+'</div></div></div>'
 items.append(dict(id=cid,profile=profiles[k],events=text))
print(keys);write('coordinator-key.csv',keys)
for rater in ('A','B'):
 pack=list(items)
 random.Random(4901 if rater=='A' else 4902).shuffle(pack)
 template=Path('rating-template.html').read_text()
 (Q/f'Rater-{rater}.html').write_text(template.replace('DATA_HERE',json.dumps(pack,ensure_ascii=False).replace('</','<\\/')).replace('RATER_HERE',rater))
