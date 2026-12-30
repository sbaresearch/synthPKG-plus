"""Metrics on the six fixed 28-day pilot extracts. No private/reference graph is used."""
import json,itertools,statistics,csv,math
from collections import Counter
from pathlib import Path
from datetime import datetime as DT,date,timedelta
D=Path(__file__).resolve().parent
def read():return json.loads((D/'normalized.json').read_text())
def valid(e):
 return bool(e['end'] and 'T' in e['start'] and 'T' in e['end'] and DT.fromisoformat(e['end'])>DT.fromisoformat(e['start']))
def byday(e):return e['start'][:10]
def overlaps(events):
 timed=[e for e in events if valid(e)]
 out=[]
 for x,y in itertools.combinations(timed,2):
  if max(DT.fromisoformat(z['start']) for z in (x,y)) < min(DT.fromisoformat(z['end']) for z in (x,y)):
   out.append((x,y))
 return out
def contact_metrics(chats,n=10):
 c=[s for s in chats if s['contact']]
 days=Counter(who for who,day in set((s['contact'],s['date']) for s in c))
 counts=Counter(s['contact'] for s in c)
 # Exact mean distinct names in all equally likely draws of n session/thread rows, without replacement.
 if len(c)>=n: unique=sum(1-math.comb(len(c)-v,n)/math.comb(len(c),n) for v in counts.values())
 else:unique=None
 return dict(named=len(c),contacts=len(days),recurring=sum(v>=2 for v in days.values()),contact_days=sum(days.values()),mean_distinct_in_10=round(unique,3) if unique else None)
def run():
 rows=[];overlap_rows=[]
 for key,source in read().items():
  evs=source['events']; chats=source['sessions'];timed=[e for e in evs if valid(e)]
  assert all(t['start'][:10]==t['end'][:10] for t in timed)
  r={'history':key,'calendar':len(evs),'missing_end':sum(not e['end'] for e in evs),'bad_interval':sum(bool(e['end']) and not valid(e) for e in evs)}
  for prefix,ev in [('',timed),('with_other_',[e for e in timed if e['participants']])]:
   pair=[(x,y) for x,y in itertools.combinations(ev,2) if byday(x)==byday(y)]
   hits=overlaps(ev); flags={e['id'] for p in hits for e in p}
   r.update({prefix+k:v for k,v in dict(timed=len(ev),days=len(set(map(byday,ev))),same_day_pairs=len(pair),overlaps=len(hits),events_overlapped=len(flags),days_with_overlap=len(set(byday(x) for x,y in hits))).items()})
   if prefix=='':overlap_rows.extend([dict(history=key,day=byday(x),both_list_others=int(bool(x['participants'] and y['participants'])),**{a+'_'+b:t[b] for a,t in [('first',x),('second',y)] for b in ['id','title','start','end','location']}) for x,y in hits])
  density=Counter(map(byday,timed))
  r['days_exactly_two']=sum(x==2 for x in density.values())
  r['overlap_days_exactly_two']=sum(density[byday(a)]==2 for a,b in overlaps(timed))
  r['days_more_than_two']=sum(x>2 for x in density.values())
  r['overlap_days_more_than_two']=len({byday(a) for a,b in overlaps(timed) if density[byday(a)]>2})
  eligible={e['id']:e for e in timed};linked=[s for s in chats if s['about'] in eligible]
  bycontact={s['contact'] for s in chats if s['contact']};uniquepeople={p for e in timed for p in e['participants']}
  r.update(timed_with_location=sum(bool(e['location']) for e in timed),geo_attached=sum(bool(e['coord']) for e in timed),distinct_participant_labels=len(uniquepeople),in_both=len(bycontact&uniquepeople),sessions_or_threads=len(chats),filler=sum(s['kind']=='filler_sessions' for s in chats),**contact_metrics(chats))
  core=[s for s in chats if s['kind']!='filler_sessions']
  r.update(nonfiller=len(core),**{'nonfiller_'+k:v for k,v in contact_metrics(core).items()})
  r.update(direct_links=len(linked) if key.startswith('S') else None,distinct_linked=len({s['about'] for s in linked}) if key.startswith('S') else None,linked_text_dates_match=sum(byday(eligible[s['about']]) in s['text'] for s in linked) if key.startswith('S') else None)
  r['empty_3day_windows']=sum(all(not(i<=int(e['start'][8:10])<=i+2) for e in timed) for i in range(1,27))
  r['three_day_windows_under_two']=sum(sum((i<=int(e['start'][8:10])<=i+2) for e in timed)<2 for i in range(1,27))
  rows.append(r);print(key,' '.join(str(v) for v in list(r.values())[1:]))
 print('HEADER',list(rows[0]))
 for group in ('PC','S'):
  print(group, {k:sum(r[k] for r in rows if r['history'].startswith(group)) for k,v in rows[-1].items() if type(v)==int and type(rows[0][k])==int})
 for name,out in [('measures',rows),('flags',overlap_rows)]:
  with open(D/(name+'.csv'),'w') as f:w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
if __name__=='__main__':run()
