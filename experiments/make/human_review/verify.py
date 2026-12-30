"""Independent offline release checks. No responses or test scores are saved."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile
from collections import Counter
from datetime import date
from score import score, read, ordinal, measures

ROOT=Path(sys.argv[1]) if len(sys.argv)>1 else Path('runs/human-v7/release')
KEY=read(ROOT/'Coordinator-only/key.json')
def load_zip(who):
    filename=ROOT/f'Reviewer-{who}.zip'
    pkg=f'{who}-review-v7'
    with zipfile.ZipFile(filename) as z:
        assert set(z.namelist())=={'START.txt','Review-'+pkg+'.html'}
        assert not z.testzip()
        page=z.read('Review-'+pkg+'.html').decode()
        assert hashlib.sha256(page.encode()).hexdigest()==KEY['packages'][pkg]['sha256']
        guide=z.read('START.txt').decode()
        assert pkg in guide and '57 / 57' in guide and 'Twelve questions' in guide
        assert '@ID@' not in guide and 'assigned questions' not in guide
    data=json.loads(page.split('id="data">')[1].split('</script>')[0])
    cases={c['id']:c for batch in data['batches'] for c in batch['cases']}
    assert list(cases)==KEY['packages'][pkg]['order']
    assert len(cases)==75
    assert [(b['session'],len(b['cases'])) for b in data['batches']]==[(1,6),(1,12),(2,12),(2,12),(2,18),(2,15)]
    assert not any(b['kind'] in ('links','flags') for b in data['batches'])
    assert 'http://' not in page and 'https://' not in page
    assert 'left_is_original' not in page and 'private_truth' not in page and 'TEST ONLY' not in page
    return data,cases

def synthetic(who,items):
    out={}
    for code,c in items.items():
        v={'note':'SOFTWARE FIXTURE ONLY'}
        for k in measures(code,KEY):v[k]='NA'
        if code[0]=='Q':v=dict(answer=KEY['cq'][code]['answer'],evidence=KEY['cq'][code]['evidence'][::-1])
        if code[0]=='B':
            m=KEY['activities'][code]
            v['fit']='Equal' if m['control'] else ('B' if m['left_is_original_for']==who else 'A')
        if code[0] in 'MT':
            m=KEY['messages'][code]
            v.update(accurate='Equal',useful='A' if m['left_is_original_for']==who else 'B',error='Neither',omit='NA')
        out[code]=v
    return dict(final=True,package=f'{who}-review-v7',answers=out)

def node_test(data,doc):
    # Exercise pure form functions in Node without a real browser, storage or files.
    js=(Path(__file__).parent/'review.js').read_text()
    js=js[js.index('const esc='):js.index('function show(c)')]
    test="""const D=input.data;const a0=input.a;
    """+js+"""
    a=a0;
    for(const c of all){
      cur=c;
      if(!finished(c))throw new Error('incomplete '+c.id);
      const html=({calendar:routine,days:routine,long,cq,pairs,activities})[c.kind](c);
      if(!html || html.includes('undefined') || html.includes('NaN'))throw new Error('render '+c.id);
    }
    const before=all[0];a[before.id].note='';if(finished(before))throw new Error('empty justification');
    """
    cmd="const input=JSON.parse(require('fs').readFileSync(0,'utf8'));"+test
    subprocess.run(['node','-e',cmd],input=json.dumps(dict(data=data,a=doc['answers'])),text=True,check=True)

def session_test(data,doc):
    """Run the shipped session and export code with in-memory storage and downloads."""
    script=(Path(__file__).parent/'review.js').read_text()
    fixture="""const input=JSON.parse(require('fs').readFileSync(0,'utf8'));
    const assert=require('node:assert/strict');
    let blob,filename;
    const elems={},document={querySelector:s=>elems[s]??={addEventListener(){}},
      createElement:()=>({click(){filename=this.download},remove(){}}),body:{append(){}}};
    document.querySelector('#data').textContent=JSON.stringify(input.data);
    const window={scrollTo(){}},localStorage={getItem(){return null},setItem(){throw Error('disabled')}};
    const URL={createObjectURL(b){blob=b;return 'memory-only'}},setTimeout=()=>{};
    """
    checks=r"""
    (async()=>{
      assert.match(root.innerHTML,/Begin session 1/);
      const q=all.find(c=>c.kind==='cq');show(q);
      record({target:{dataset:{k:"answer"},type:"radio",value:q.options[0]}});
      assert.ok(!finished(q));
      const tick=checked=>record({target:{dataset:{proof:q.records[0].id},type:"checkbox",checked}});
      tick(true);assert.ok(finished(q));show(q);assert.ok(finished(q));
      tick(false);assert.ok(!finished(q));overview();
      a=Object.fromEntries(all.slice(0,18).map(c=>[c.id,input.a[c.id]]));
      overview();assert.match(root.innerHTML,/18 \/ 18 complete/);
      assert.match(root.innerHTML,/Continue session 2/);
      download(true);assert.equal(blob,undefined);
      download(false);assert.equal(filename,D.id+'-backup.json');
      const backup=blob;a={};
      const restore=file=>$('#load').onchange({target:{files:[file]}});
      await restore(new Blob([JSON.stringify({package:'other',answers:{}})]));
      assert.match($('#msg').innerHTML,/Could not read/);
      await restore(backup);
      assert.equal(count(all),18);assert.match(root.innerHTML,/Continue session 2/);
      assert.equal(all.find(c=>!finished(c)).block,2);
      a=input.a;overview();assert.match(root.innerHTML,/Download final answers/);
      download(true);assert.equal(filename,D.id+'-FINAL.json');
      assert.deepEqual(JSON.parse(await blob.text()),{package:D.id,final:true,answers:a});
    })().catch(e=>{console.error(e);process.exitCode=1});
    """
    subprocess.run(['node','-e',fixture+script+checks],input=json.dumps(dict(data=data,a=doc['answers'])),text=True,check=True)

def check_release():
    d1,one=load_zip('A')
    d2,two=load_zip('B')
    joint=one.keys() & two.keys()
    assert len(joint)==75
    assert {q for q in joint if q.startswith("Q")}=={f'Q{i}' for i in range(1,13)}
    assert d1['people']==d2['people']
    assert [c['id'] for c in d1['batches'][3]['cases']]!=[c['id'] for c in d2['batches'][3]['cases']]
    assert sum(len(c['records']) for c in d1['batches'][3]['cases'])==40
    for code,ref in KEY['cq'].items():
        c=one[code]
        assert c['options']==ref['options'] and ref['answer'] in c['options']
        assert 2<=len(c['records'])<=5 and len(set(c['options']))==4
        assert {r['id'] for r in c['records']}==set(ref['sources'])
        assert set(ref['evidence'])<=set(ref['sources']) and ref['evidence']
        assert set(c)=={'id','question','options','records'}
    for code in joint:
        c=one[code]
        if code.startswith('B'):
            assert c['left']==two[code]['right'] and c['right']==two[code]['left']
            assert (c['left']==c['right'])==KEY['activities'][code]['control']
            assert c['context'] and all(row in c['calendar'] for row in c['context'])
            assert all(c[x]==two[code][x] for x in ('context','calendar','profile','hours'))
            assert not {'models','events','control','field','original','outcome','history'}.intersection(c)
        elif code.startswith('M'):
            assert c['left']==two[code]['right'] and c['right']==two[code]['left']
            assert (c['left']==c['right'])==KEY['messages'][code]['control']
        else: assert c==two[code]
    changed=[m for m in KEY['messages'].values() if not m['control']]
    assert len(changed)==len({m['history'] for m in changed})==13
    assert len(KEY['messages'])==18 and Counter(m['left_is_original_for'] for m in changed)=={'A':7,'B':6}
    edits=[e for e in KEY['activities'].values() if not e['control']]
    assert len(edits)==13 and len({e['history'] for e in edits})==12
    assert Counter(t for e in edits for t in e['models'])=={'mini':8,'astra':10}
    assert sorted(Counter(e['left_is_original_for'] for e in edits).values())==[6,7]
    assert Counter(e['field'] for e in edits)=={'contact':11,'start':2}
    for data in (d1,d2):
        assert [sum(b['minutes'] for b in data['batches'] if b['session']==s) for s in (1,2)]==[57,57]
        days=data['batches'][2]['cases']
        profiles=[]
        for j in range(6):
            p,q=[KEY['days'][days[x]['id']] for x in (j,j+6)]
            assert p['history'][:-5]==q['history'][:-5] and p['date']==q['date']
            assert {p['history'][-4],q['history'][-4]}=={'S','P'}
            profiles.append(p['history'][:-5].split('-',1))
        assert Counter(x[0] for x in profiles)=={'AT':2,'DE':2,'FR':2}
        assert sorted(Counter(x[1] for x in profiles).values())==[1]*6
    for p,row in d1['people'].items():
        assert len({r[1][:7] for r in row['rows']})==36
        assert len(row['windows'])==3
        assert sum(w['what'].startswith('Stable') for w in row['windows'])==1
        prev='0000'
        for w in row['windows']:
            assert w['begin']>prev
            assert (date.fromisoformat(w['end'])-date.fromisoformat(w['begin'])).days==55
            assert any(w['begin']<=r[1]<w['pivot'] for r in row['rows'])
            assert any(w['pivot']<=r[1]<=w['end'] for r in row['rows'])
            prev=w['end']
    assert len(d1['people'])==6
    docs={w:synthetic(w,items) for w,items in [('A',one),('B',two)]}
    node_test(d1,copy.deepcopy(docs['A']))
    node_test(d2,copy.deepcopy(docs['B']))
    session_test(d1,docs['A'])
    session_test(d2,docs['B'])
    report=score(KEY,docs)
    for w in 'AB':
        assert report['pair_counts']['Edited '+w]['useful']=={'Original':13}
        assert report['pair_counts']['Identical '+w]['accurate']=={'Equal':5}
        assert report['activity_counts']['Edited '+w]=={'Revision':13}
        assert report['activity_counts']['Identical '+w]=={'Equal':2}
    assert len(report['matched_routines'])==12
    assert all(v[w]['exact'] for v in report['competency_questions'].values() for w in 'AB' if w in v)
    assert len(report['competency_questions'])==12
    assert report['cq_summary']['agreement']['same_answer_and_evidence']==12
    wrong=copy.deepcopy(docs)
    wrong['A']['answers']['Q1']['evidence']=['A']
    wrong['B']['answers']['Q2']['answer']=next(x for x in KEY['cq']['Q2']['options'] if x!=KEY['cq']['Q2']['answer'])
    brief=score(KEY,wrong)['cq_summary']
    assert brief['inspect']==['Q1','Q2'] and brief['agreement']['same_answer_and_evidence']==10
    assert brief['by_researcher']['A']==dict(answer_match=12,evidence_match=11,exact=11)
    assert report['ratings']['Changes adaptation']['A']['NA']==12
    assert report['ratings']['Stable continuity']['A']['NA']==6
    assert report['ratings']['Full history overall']['A']['NA']==6
    for mutation in ('partial','wrongreviewer','missing','wrongq','missingEvidence','wrongEvidence','wrongFit','v6'):
        bad=copy.deepcopy(docs)
        if mutation=='partial':bad['A']['final']=False
        if mutation=='wrongreviewer':bad['A']=bad['B']
        if mutation=='missing':del bad['A']['answers']['L1']['overall']
        if mutation=='wrongq':bad['A']['answers']['Q3']=bad['A']['answers'].pop('Q4')
        if mutation=='v6':bad['A']['package']='A-review-v6'
        if mutation=='wrongFit':bad['A']['answers']['B01']['fit']='unknown'
        if mutation=='missingEvidence':bad['A']['answers']['Q2']['evidence']=[]
        if mutation=='wrongEvidence':bad['A']['answers']['Q2']['evidence']=['Z']
        try:score(KEY,bad)
        except ValueError:pass
        else:raise AssertionError('Accepted malformed return '+mutation)
    print('Both packages passed: 75 cases each, all 12 PKG-100 CQs shared, 6 matched pairs, 6 histories, 18 message pairs and 15 activity pairs.')

if __name__=='__main__':
    assert ordinal([('1','1'),('5','5')])==1
    assert ordinal([('NA','1'),('5','5')]) is None
    assert ordinal([('1','5'),('5','1')])<0
    check_release()
