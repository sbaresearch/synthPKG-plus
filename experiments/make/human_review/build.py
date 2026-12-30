"""Package the review offline. Run from repository root with PYTHONPATH=.:experiments/make."""
import csv, json, random, re, sys, shutil, zipfile, hashlib
from collections import Counter
from itertools import combinations
from pathlib import Path
from pkg100_cases import build_cases, observed
from activity_cards import activity_cases
from long_cards import build_long, extract

HERE = Path(__file__).resolve().parent
RUN=Path("runs")
WORK=RUN/"human-v7"
OUT=Path(sys.argv[1]) if len(sys.argv)>1 else WORK/"release"
STUDY=Path(sys.argv[3]) if len(sys.argv)>3 else RUN/"confirm12"
DARK=OUT/"Coordinator-only"
def load(p):
    return json.loads(p.read_text())
def dump(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=1))
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def paired_days(quarter):
    """Match dates within person. Do not select by scores or changes."""
    from datetime import date,timedelta
    rng=random.Random(4377)
    out,key=[],{}
    for s in sorted(quarter.glob('*_S_01')):
        folders=[s,quarter/s.name.replace('_S_','_P_')]
        runs=[load(root/'initial/records.json') for root in folders]
        def eligible(rows,start,end):
            active=[r for r in rows if r["kind"] in ("meeting","purchase","trip")
                    and r["id"] not in ("review","journey") and start<=r["start"][:10]<=end]
            return len(active)>=2 and any(r["kind"]=="meeting" for r in active)
        dates=[]
        for i in range(88):
            dt=date(2026,1,1)+timedelta(days=i)
            x,y=str(dt),str(dt+timedelta(days=2))
            if all(eligible(run,x,y) for run in runs):dates.append((x,y))
        start,end=rng.choice(dates)
        for folder,rows0 in zip(folders,runs):
            code='H'+str(rng.randrange(100000000,1000000000))
            plan=load(folder/'profile.json')
            focus={r['id'] for r in rows0 if r['start'][:10]<=end and r.get('end',r['start'])[:10]>=start}
            anchors=focus|{r['about'] for r in rows0 if r['id'] in focus and 'about' in r}
            visible=sorted([r for r in rows0 if r['id'] in anchors or r.get('about') in anchors],key=lambda r:(r['start'],r['text']))
            ids={r['id']:f'R{i}' for i,r in enumerate(visible,1)}
            view=[dict(record=ids[r['id']],context_only=r['id'] not in focus,refers_to=ids.get(r.get('about')),
                       **{k:r[k] for k in ('start','end','kind','place','contact','text') if k in r}) for r in visible]
            out.append(dict(id=code,date=start,records=view,profile={k:plan[k] for k in ('job','city','age','work_mode','weekly_hours','contacts')}))
            key[code]=dict(history=folder.name,date=start,eligible=len(dates),evidence={v:k for k,v in ids.items()})
    return key,out

def calendars():
    ext=RUN/'external'
    text=(ext/'Rater-A.html').read_text()
    calendar=json.JSONDecoder().raw_decode(text.split('const items=',1)[1])[0]
    assert len(calendar)==12
    for c in calendar:
        assert not re.search(r'<(?!/?(div|time|strong|h3|p)\b)|\bon\w+=', c['events'],re.I)
    return [{k:x[k] for k in ('id','profile','events')} for x in calendar]

def select_pairs(everyday,key):
    # Draw once from the complete set of admissible subsets, without using scores.
    by_person=[everyday[n:n+2] for n in range(0,len(everyday),2)]
    def profile(pair):
        return key[pair[0]['id']]['history'][:-5].split('-',1)
    def balanced(selection):
        countries,templates=zip(*(profile(pair) for pair in selection))
        return sorted(Counter(countries).values())==[2,2,2] and sorted(Counter(templates).values())==[1]*6
    choices=[p for p in combinations(by_person,6) if balanced(p)]
    selected=list(random.Random(72601).choice(choices))
    return selected,{x['id']:key[x['id']] for pair in selected for x in pair}

def msg_cases():
    candidates=load(STUDY/'audit/cases.json')
    # Only the standard procedure and its identical controls enter human review.
    # Check every candidate against the actual stored messages before sampling.
    changed,same=[],[]
    for _,x in sorted(candidates.items()):
        if not {'standard','control'}.intersection(x['arms']):continue
        assert x['cohort']=='confirmation'
        folder=STUDY/'confirmation'/x['history']
        initial={r['id']:r for r in load(folder/'initial/records.json')}
        revised={r['id']:r for r in load(folder/'revised/records.json')}
        source=initial[x['id']]
        x=dict(x,event=source['about'])
        assert source['text']==x['before'] and initial[x['event']]['start']==x['start']
        if 'standard' in x['arms']:
            assert revised[x['id']]['text']==x['after']!=x['before']
            changed.append(x)
        else:
            assert x['before']==x['after']
            same.append(x)
    assert len(same)==24
    histories=sorted({x['history'] for x in changed})
    assert len(changed)==27 and len(histories)==13
    rng=random.Random(75312)
    edits=[rng.choice([x for x in changed if x['history']==h]) for h in histories]
    items=edits+rng.sample(same,5)
    sides=['A','B']*6+['A']
    rng.shuffle(sides)
    sides+=['A','B','B','A',rng.choice('AB')]
    combined=list(zip(sides,items))
    rng.shuffle(combined)
    cards={}
    key={}
    for i,(side,v) in enumerate(combined,1):
        code='M'+str(i).zfill(2)
        cards[code]={k:v[k] for k in ('sent','start','weekday','place','title','planned_topic','counterpart')}
        key[code]=dict(history=v['history'],message=v['id'],event=v['event'],control=v['before']==v['after'],
                       left_is_original_for=side)
        cards[code].update(id=code,left=v['before'],right=v['after'])
    return cards,key

def emit(who,batches,other):
    pkg=f"{who}-review-v7"
    doc=dict(id=pkg,who=who,batches=batches,**other)
    payload=json.dumps(doc,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    html=(HERE/'reader.html').read_text().replace('/*SCRIPT*/',(HERE/'review.js').read_text()).replace('/*PAYLOAD*/',payload)
    assert '/*PAYLOAD*/' not in html
    assert not any(token in html for token in ('_S_01','_P_01','left_is_original','private_truth','"expected":','"actual":','"history":"long','"after":','"before":','"arm":','"correct":','"planner":','"version":"initial"'))
    root=OUT
    root.mkdir(exist_ok=True)
    label=f'Reviewer-{who}'
    guide=(HERE/'START.txt').read_text().replace('@REVIEWER@',who).replace('@ID@',pkg)
    with zipfile.ZipFile(root/(label+'.zip'),'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('START.txt',guide)
        z.writestr('Review-'+pkg+'.html',html)
    (WORK/(pkg+'.html')).write_text(html)
    return dict(order=[x['id'] for b in batches for x in b['cases']], sha256=hashlib.sha256(html.encode()).hexdigest())

def build():
    DARK.mkdir(parents=True,exist_ok=True)
    WORK.mkdir(exist_ok=True,parents=True)
    if len(sys.argv)>2:
        extract(Path(sys.argv[2]),WORK/'long')
    elif len(list((WORK/'long').glob('long??.json')))!=6:
        raise ValueError('Provide the six-history ZIP as the second argument.')
    people, mapping=build_long(WORK/'long')
    dump(DARK/'longitudinal-record-map.json',mapping)
    quarter=STUDY/'confirmation'
    ekey,everyday=paired_days(quarter)
    assert len(everyday)==len(set(v['history'] for v in ekey.values()))==24
    groups,ekey=select_pairs(everyday,ekey)
    cal=calendars()
    # The coordinator keeps the human scoring key separate from the public generator.
    import os
    key_path=Path(os.environ.get('SYNTHPKG_REVIEW_KEY', WORK/'release/Coordinator-only/key.json'))
    if not key_path.is_file():
        raise FileNotFoundError('Set SYNTHPKG_REVIEW_KEY to the private v6 coordinator key.json. '
                                'To check the twelve excerpts alone run pkg100_cases.py.')
    cq,gold=build_cases(observed(), load(key_path)['cq'])
    extKey={r['case']:r for r in rows(RUN/'external/coordinator-key.csv')}
    cards,msgkey=msg_cases()
    activities,actkey=activity_cases()
    k=dict(cq=gold,days=ekey,calendar=extKey,packages={},messages=msgkey,activities=actkey,
           longitudinal={p:d['windows'] for p,d in people.items()})
    for who in 'AB':
        rng=random.Random(831293 if who=='A' else 50792)
        boxes=[]
        def batch(session,name,title,minutes,items,shuffle=True):
            boxes.append(dict(session=session,kind=name,title=title,minutes=minutes,
                              cases=rng.sample(items,len(items)) if shuffle else items))
        batch(1,'long','Three-year histories',45,[dict(person=p,id=p) for p in people])
        batch(1,'calendar','Calendar excerpts',12,cal)
        pairs=[list(g) for g in groups]
        rng.shuffle(pairs)
        for pair in pairs:rng.shuffle(pair)
        batch(2,'days','Everyday routines',12,[p[j] for j in (0,1) for p in pairs],False)
        # Order the same cases independently without changing any other task.
        questions=random.Random(74101 if who=='A' else 74102).sample(cq,len(cq))
        batch(2,'cq','Questions and evidence',20,questions,False)
        msgs=[]
        for code,card in cards.items():
            a,b=card['left'],card['right']
            if msgkey[code]['left_is_original_for']!=who:a,b=b,a
            msgs.append(dict(card,left=a,right=b))
        batch(2,'pairs','Message pairs',13,msgs)
        review=[]
        for code,card in activities.items():
            a,b=card['left'],card['right']
            if actkey[code]['left_is_original_for']!=who:a,b=b,a
            review.append(dict(card,left=a,right=b))
        batch(2,'activities','Activities in context',12,review)
        k['packages'][f'{who}-review-v7']=emit(who,boxes,dict(people=people))
    dump(DARK/'key.json',k)
    for name in ['score.py','COORDINATOR.md']:
        if (HERE/name).exists():shutil.copyfile(HERE/name,DARK/name)
    print([ (k,len(v['order'])) for k,v in k['packages'].items()])

if __name__=="__main__":build()
