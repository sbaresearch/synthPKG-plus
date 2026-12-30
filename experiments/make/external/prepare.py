from pathlib import Path
import json
from rdflib import Graph, Namespace, RDF
from rdflib.namespace import FOAF
from collections import Counter
import datetime as dt
D=Path(__file__).resolve().parent
S=Namespace("https://schema.org/");SP=Namespace("https://w3id.org/synthpkg/"); SI=Namespace('http://rdfs.org/sioc/ns#')
START='2026-03-01'; END='2026-03-29'
def in_window(st): return START <= st[:10] < END
def stamp(st):return str(st) if st is not None else ''
def field(xs):return sorted(set(x for x in xs if x))
def load_external(key, transform=None):
 data=json.loads((D/(key+'_app_logs.json')).read_text())
 if transform:transform(data)
 assert data['log_window']['start_date']<=START and data['log_window']['end_date']>=END
 events=[];sessions=[]
 for v in data['calendar']['events']:
  if not in_window(v['date']):continue
  events.append(dict(id=v['event_id'],start=v['date']+'T'+v['start_time'],end=v['date']+'T'+v['end_time'],title=v['title'],location=v.get('location') or '',coord=False,participants=field(t for t in (v.get('participants') or []) if t!=data['persona_name']),category='',description=v['notes'],mode=''))
 for sub,rows in data['messenger'].items():
  for v in rows:
   if not in_window(v['date']):continue
   sessions.append(dict(id=v['session_id'],date=v['date'],contact=v['contact'],kind=sub,n=len(v['messages']),text=' '.join(k['text'] for k in v['messages']),about='',name=v['contact']))
 return events,sessions
def load_synth(j, transform=None):
 g=Graph().parse(D/f'S{j}/observed_pkg.ttl')
 if transform:transform(g)
 bg=Graph().parse(D/f'S{j}/background_kg.ttl')
 p=list(g.subjects(RDF.type,Namespace('https://w3id.org/llm-persona#').LLMPersona));assert len(p)==1,p
 def locinfo(loc):
  if not loc:return '',False
  coords=any((loc,pr,None) in ag for pr in (S.geo,S.latitude,S.longitude,SP.latitude,SP.longitude) for ag in (g,bg))
  return str(loc),coords
 events=[];sessions=[]
 for e in sorted(set(g.subjects(RDF.type,S.Event)), key=str):
  get=lambda pr:stamp(g.value(e,pr))
  st=get(S.startDate)
  if not in_window(st):continue
  loc,coord=locinfo(g.value(e,S.location))
  events.append(dict(id=str(e),start=st,end=get(S.endDate),title=get(S.name),location=loc,coord=coord,participants=field(str(t) for t in g.objects(e,S.attendee) if t!=p[0]),category=get(SP.eventCategory),description=get(S.description),mode=get(SP.meetingMode)))
 for e in sorted(set(g.subjects(RDF.type,SI.Thread)),key=str):
  get=lambda pr:stamp(g.value(e,pr))
  st=get(S.dateCreated)
  if not in_window(st):continue
  sender=g.value(e,S.sender)
  contact=str(sender) if sender and sender!=p[0] else ''
  name=stamp(g.value(sender,FOAF.name)) if sender else ''
  sessions.append(dict(id=str(e),date=st[:10],contact=contact,kind='email',n=int(get(SP.messageCount) or 0),text=(get(S.name)+' '+get(SP.emailBody)).strip(),about=get(S.about),name=name))
 return events,sessions
if __name__=='__main__':
 allrows={}
 for spec in json.loads((D/'manifest.json').read_text()):
  j=spec['id']
  for key,(evs,ss) in [('PC'+str(j),load_external(spec['public_id'])),('S'+str(j),load_synth(j))]:
   assert len(set(e['id'] for e in evs))==len(evs)
   assert len(set(s['id'] for s in ss))==len(ss)
   allrows[key]={'events':sorted(evs,key=lambda e:(e['start'],e['id'])),'sessions':sorted(ss,key=lambda s:(s['date'],s['id']))}
   print(key,len(evs),len(ss),Counter(e['category'] for e in evs),Counter(s['kind'] for s in ss))
 (D/'normalized.json').write_text(json.dumps(allrows,indent=2))
