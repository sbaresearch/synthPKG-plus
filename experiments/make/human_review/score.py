"""Score only two complete independent returns. Python 3.10+ standard library."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import argparse

HOME = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def ordinal(pairs):
    """Two coders. Pool category frequencies only from jointly rated items."""
    pp=[(int(u),int(v)) for u,v in pairs if "NA" not in (u,v)]
    counts=Counter(x for pair in pp for x in pair)
    total=2*len(pp)
    if len(counts)<2:
        return None
    rank={i:sum(n for v,n in counts.items() if v<i)+counts[i]/2 for i in counts}
    d=lambda i,j:(rank[i]-rank[j])**2
    observed=sum(d(i,j) for i,j in pp)/len(pp)
    expected=sum(n*m*d(i,j) for i,n in counts.items() for j,m in counts.items())/(total*(total-1))
    return round(1-observed/expected,5)


def measures(code,key):
    if code.startswith(('V','H')):
        return ['feasibility','plausibility']
    if code.startswith('L'):
        out=['overall']
        for w in key['longitudinal'][code]:
            fields=['feasibility','plausibility','continuity']
            if not w['what'].startswith('Stable'):
                fields.append('adaptation')
            out.extend(w['id']+'_'+field for field in fields)
        return out
    return []


def check(key,doc,who):
    pkg=f'{who}-review-v7'
    require(doc.get('package')==pkg and doc.get('final') is True, f'Expected a final return for {pkg}.')
    a=doc['answers']
    require(set(a)==set(key['packages'][pkg]['order']),f'{pkg} case IDs differ.')
    for code,v in a.items():
        def valid(condition):require(condition, f'Incomplete or invalid response in {pkg}, {code}')
        note=bool(v.get('note','').strip())
        if code[0]!="Q":valid(note)
        for k in measures(code,key):
            valid(v.get(k) in ['1','2','3','4','5','NA'])
        if code[0]=='B':
            valid(v.get('fit') in ['A','B','Equal','NA'])
        if code[0]=='M':
            for k in ['accurate','useful']:valid(v.get(k) in ['A','B','Equal','NA'])
            for k in ['omit','error']:valid(v.get(k) in ['A','B','Both','Neither','NA'])
        if code[0]=='Q':
            ref=key['cq'][code]
            valid(v.get('answer') in ref['options'])
            ids=v.get('evidence')
            valid(isinstance(ids,list) and ids and all(isinstance(s,str) and s in ref['sources'] for s in ids))
            valid(len(ids)==len(set(ids)))
    return a


def score(key,docs):
    answers={who:check(key,docs[who],who) for who in 'AB'}
    ordered=sorted(set(answers['A'])|set(answers['B']))
    ratings=defaultdict(dict)
    by_history=defaultdict(dict)
    comparisons=defaultdict(dict)
    msg=defaultdict(lambda:defaultdict(Counter))
    review,questions={},{}
    activities={}
    activity_counts=defaultdict(Counter)
    for code in ordered:
        if code[0]=='H':
            history=key['days'][code]['history']
            group='Routines'
        elif code[0]=='V':
            history=key['calendar'][code]['history']
            group='Calendar'
        elif code[0]=='L':
            history=code
        for field in measures(code,key):
            vals=[answers[w][code][field] for w in 'AB']
            unit,measure=code,field
            if code[0]=='L':
                group='Full history'
                if field!='overall':
                    unit,measure=field.split('_')
                    window=next(w for w in key['longitudinal'][code] if w['id']==unit)
                    group='Stable' if window['what'].startswith('Stable') else 'Changes'
            ratings[group+' '+measure][unit]=vals
            by_history[history][unit+' '+measure]=vals
            if group=='Routines':
                comparisons[history[:-5]+' '+measure][history[-4]]=vals
        for who in 'AB':
            if code not in answers[who]:
                require(code.startswith('Q'), 'Missing shared assessment')
                continue
            v=answers[who][code]
            if code[0]=='Q':
                ref=key['cq'][code]
                answer=v['answer']==ref['answer']
                evidence=set(v['evidence'])==set(ref['evidence'])
                questions.setdefault(code,{})[who]=dict(answer=v['answer'],evidence=sorted(v['evidence']),
                     note=v.get('note',''),answer_match=answer,evidence_match=evidence,exact=answer and evidence)
            if code[0]=='B':
                item=key['activities'][code]
                original='A' if who==item['left_is_original_for'] else 'B'
                choice=v['fit']
                if choice in ('A','B') and not item['control']:
                    choice='Original' if choice==original else 'Revision'
                activities.setdefault(code,dict(history=item['history'],models=item['models'],events=item['events'],field=item['field'],control=item['control']))[who]=choice
                activity_counts[('Identical ' if item['control'] else 'Edited ')+who][choice]+=1
            if code[0]=='M':
                m=key['messages'][code]
                side='A' if who==m['left_is_original_for'] else 'B'
                def decode(x):
                    if x not in ('A','B') or m['control']:return x
                    return 'Original' if x==side else 'Revision'
                result={k:decode(v[k]) for k in ['accurate','useful','error','omit']}
                review.setdefault(code,{'history':m['history'],'control':m['control']})[who]=result
                kind='Identical' if m['control'] else 'Edited'
                for k,r in result.items():
                    msg[kind+' '+who][k][r]+=1
                    if not m['control']:
                        msg[m['history']+' '+who][k][r]+=1
    shared={q for q,d in questions.items() if 'A' in d and 'B' in d}
    require(shared=={f'Q{i}' for i in range(1,13)} and len(questions)==12,'Unexpected CQ assignments')
    for q in shared:
        x,y=questions[q]['A'],questions[q]['B']
        questions[q]['same_answer']=x['answer']==y['answer']
        questions[q]['same_evidence']=x['evidence']==y['evidence']
        questions[q]['same_answer_and_evidence']=questions[q]['same_answer'] and questions[q]['same_evidence']
        questions[q]['review_discrepancy']=not (x['exact'] and y['exact'])
    for row in activities.values():
        row['same_judgment']=row['A']==row['B']
    result=dict(activity_counts=activity_counts,activity_results=activities,protocol='two-session-v7',ratings={},by_history=by_history,matched_routines=comparisons,
                competency_questions=questions,shared_questions=sorted(shared),pair_counts=msg,decoded_pairs=review)
    result['cq_summary']=dict(cases=len(shared),responses=2*len(shared),
        by_researcher={w:{k:sum(c[w][k] for c in questions.values()) for k in ('answer_match','evidence_match','exact')} for w in 'AB'},
        agreement={k:sum(c[k] for c in questions.values()) for k in ('same_answer','same_evidence','same_answer_and_evidence')},
        inspect=[f'Q{i}' for i in range(1,13) if questions[f'Q{i}']['review_discrepancy']])
    for k,j in ratings.items():
        pairs=list(j.values())
        result['ratings'][k]=dict(A=Counter(p[0] for p in pairs),B=Counter(p[1] for p in pairs),
                     joint=sum('NA' not in p for p in pairs),alpha=ordinal(pairs))
    result['preference_agreement']={f:dict(agree=sum(r['A'][f]==r['B'][f] for r in review.values() if not r['control'] and 'NA' not in (r['A'][f],r['B'][f])),
                      jointly_assessed=sum(not r['control'] and 'NA' not in (r['A'][f],r['B'][f]) for r in review.values())) for f in ('accurate','useful','error','omit')}
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('A',type=Path)
    parser.add_argument('B',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    report=score(read(HOME/'key.json'),{'A':read(args.A),'B':read(args.B)})
    out=args.output or Path('two-session-assessment.json')
    with out.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2,ensure_ascii=False)
    print('Saved',out)
