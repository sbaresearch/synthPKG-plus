"""Score a pair of blinded v14 files offline. Standard Python 3.9+."""
from pathlib import Path
import csv,sys,json
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
K=read(HERE/'key.json')
def require(test,txt):
 if not test:raise ValueError(txt)
tags={'routines':'routine','cq':'question','participants':'comparison'}
ids={i:kind for kind in tags for i in K[kind]}
def gather(files):
 r={}
 for f in files:
  x=read(f)
  require(x.get('id') in K['packages'] and x.get('kind') in ['final','partial'],'Use only v14 FINAL or PARTIAL files.')
  w=x['id'][0]
  require(w not in r,'Duplicate review letter.')
  a=x.get('answers')
  require(type(a)==dict and a and set(a)<=set(ids),'Unexpected or empty response file.')
  require((x['kind']=='final')==(len(a)==len(ids)) and x.get('complete') is (x['kind']=='final'),'Wrong completion flag.')
  r[w]=a
 require(set(r)==set('AB'),'One A and one B file are required.')
 return r
def evaluate(files):
 answers=gather(files)
 out={};rows=[];raw=defaultdict(dict);prefs=defaultdict(Counter)
 paired=defaultdict(dict)
 for w in 'AB':
  stats=defaultdict(Counter)
  for id,kind in ids.items():
   k=K[kind][id];tag=tags[kind]
   if kind=='participants':tag='message' if k['category']=='message' else 'activity'
   if id not in answers[w]:stats['omitted'][tag]+=1;continue
   a=answers[w][id];require(type(a)==dict,'Malformed item '+id)
   stats['completed'][tag]+=1
   model='';data={}
   if kind=='routines':
    first=k['first'][w]
    for f,m in zip(('one','two'),(first,'LLM' if first=='Rule' else 'Rule')):
     v=a.get(f);require(v in ('1','2','3','4','5','unknown'),'Invalid rating '+id)
     data[m]=v;stats['plausibility.'+m][v]+=1
     paired['plausibility',w,k['person']][m]=v
   if kind=='cq':
    ans=a.get('answer')
    require(ans in k['options'],'Invalid answer '+id)
    ac=ans==k['answer']
    data={'answer':ans}
    stats['cq']['answer_correct']+=int(ac);stats['cq']['items']+=1
    if k['evidence_required']:
     recs=a.get('proof')
     require(type(recs)==list and recs and len(recs)==len(set(recs)) and set(recs)<=set(k['sources']),'Invalid supporting records '+id)
     ec=set(recs)==set(k['evidence'])
     data['evidence']=' '.join(sorted(recs))
     stats['cq']['evidence_items']+=1;stats['cq']['evidence_correct']+=int(ec)
     stats['cq']['both_correct']+=int(ac and ec)
   if kind=='participants':
    v=a.get('preference');require(v in ('left','right','equal','unknown'),'Invalid preference '+id)
    pos=k['A_original_left'] if w=='A' else not k['A_original_left']
    if v in ('left','right'):v='original' if ((v=='left')==pos) else 'revised'
    group='message' if k['category']=='message' else 'activity'
    tag=group;data['preference']=v
    model={'after':'revised','before':'original','equal':'equal'}.get(k['model'],'unresolved')
    stats['preference.'+group][v]+=1;stats['category.'+k['category']][v]+=1
    prefs[w+' '+k['person']+' '+k['method']][v]+=1
    metric=stats['model_agreement.'+group]
    if model=='unresolved' or v=='unknown':metric['excluded']+=1
    else:metric['assessable']+=1;metric['agree']+=int(v==model)
   for f,v in data.items():
    expected=(k['answer'] if f=='answer' else ' '.join(sorted(k['evidence'])) if f=='evidence' else '')
    method=f if kind=='routines' else k.get('method','')
    measure='plausibility' if kind=='routines' else f
    raw[tag+'.'+measure,(id,method)][w]=v
    rows.append(dict(reviewer=w,task=tag,item=id,person=k.get('person',''),method=method,date=k.get('day',''),condition=k.get('condition',k.get('category','')),measure=measure,response=v,cq_key=expected,cq_match=(int(v==expected) if expected else ''),model=model))
  out[w]=dict(stats)
 agree=defaultdict(Counter)
 for (metric,item),ab in raw.items():
  g=agree[metric]
  if len(ab)<2:g['one_missing']+=1;continue
  if 'unknown' in ab.values():g['insufficient']+=1;continue
  g['assessable']+=1;g['agree']+=int(ab['A']==ab['B'])
  if metric.endswith('.preference') and ab['A']==ab['B']:g['both_'+ab['A']]+=1
 for v in agree.values():v['fraction']=round(v['agree']/v['assessable'],4) if v['assessable'] else None
 out['agreement']=dict(agree);out['preferences_by_history']=dict(prefs)
 pairedout=defaultdict(Counter)
 for (f,w,p),m in paired.items():
  pair=pairedout[w+'.'+f]
  if len(m)<2 or 'unknown' in m.values():pair['unpaired']+=1;continue
  pair['Rule_higher' if m['Rule']>m['LLM'] else 'LLM_higher' if m['LLM']>m['Rule'] else 'equal']+=1
 out['within_person_ratings']=dict(pairedout)
 return out,rows
def simple(s):
 lines=['Independent reviews  /  v14','Counts describe the selected examples only.','']
 for w in 'AB':
  z=s[w];cq=z.get('cq',{})
  lines+=['Reviewer '+w+'   |   '+str(sum(z['completed'].values()))+'/30 complete',
    'Questions   |   '+str(cq.get('answer_correct',0))+'/'+str(cq.get('items',0))+' correct answers',
    'Supporting records   |   '+str(cq.get('evidence_correct',0))+'/'+str(cq.get('evidence_items',0))+' exact selections, '+str(cq.get('both_correct',0))+'/'+str(cq.get('evidence_items',0))+' with both answer and selection correct']
  pair=s['within_person_ratings'].get(w+'.plausibility',{})
  lines.append('Routine plausibility   |   '+', '.join(str(pair.get(label,0))+' '+label.replace('_',' ') for label in ('Rule_higher','LLM_higher','equal','unpaired')))
  for g in ('message','activity'):
   d=z.get('preference.'+g,{})
   lines.append(g.title()+' comparisons   |   '+', '.join(str(d.get(p,0))+' '+p for p in ('revised','original','equal','unknown')))
   model=z.get('model_agreement.'+g,{})
   lines.append('  Agreement with the model   |   '+str(model.get('agree',0))+'/'+str(model.get('assessable',0))+' assessable, '+str(model.get('excluded',0))+' excluded')
  lines.append('')
 lines+=['Exact agreement between reviewers on assessable items']
 for key,g in sorted(s['agreement'].items()):lines.append(key+'   |   '+str(g.get('agree',0))+'/'+str(g.get('assessable',0)))
 lines+=['','See summary.json for ratings by method, paired results and model agreement.','See responses.csv for individual responses. Unknown means insufficient evidence.']
 return '\n'.join(lines)+'\n'
if __name__=='__main__':
 if len(sys.argv)!=3:sys.exit('Supply both response files, one from A and one from B.')
 s,rows=evaluate(sys.argv[1:]);dest=Path.cwd()/'review-results';dest.mkdir(exist_ok=True)
 (dest/'summary.json').write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf-8')
 (dest/'overview.txt').write_text(simple(s),encoding='utf-8')
 with (dest/'responses.csv').open('w',newline='',encoding='utf-8-sig') as file:
  wr=csv.DictWriter(file,list(rows[0]));wr.writeheader();wr.writerows(rows)
 print(simple(s));print('Files written to',dest)
