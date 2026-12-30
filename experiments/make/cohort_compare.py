"""Paired release audit. Read-only for both cohorts. Run old and new CQ12 on the same people."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import json
from pathlib import Path
import hashlib
from rdflib import Graph,URIRef
from rdflib.namespace import SKOS
from cohort_cq import PREFIX, OBS, P, S, digest, write, cq12

def load(path):
    return json.loads(path.read_text())

def baseline(folder):
    raw=(folder/'history.nq').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==load(folder/'receipt.json')['sha256']
    me=URIRef(load(folder/'plan.json')['uri'])
    # Exact projection for both queries. Other predicates cannot affect any matches.
    wanted={x.n3().encode() for x in (P.hasEvent,P.hasLocationVisit,P.hasOnlineOrder,P.hasTransaction,
        S.about,S.category,S.description,S.attendee,SKOS.inScheme,SKOS.prefLabel,
        URIRef('https://w3id.org/llm-persona#hasInterest'),URIRef('https://w3id.org/llm-persona#preferenceTarget'))}
    g=Graph().parse(data=b'\n'.join(line[:-len(OBS)]+b' .' for line in raw.splitlines()
         if line.endswith(OBS) and line.split(b' ',2)[1] in wanted),format='nt')
    def rows(query):
        return sorted([[None if x is None else str(x) for x in row]
                       for row in g.query(PREFIX+query.replace('@me',me.n3()))],key=json.dumps)
    old=rows(cq12.ORIGINAL)
    archived=load(folder/'responses.json')['12']
    assert old==archived['rows'] and ''.join(archived['sparql'].split())==''.join((PREFIX+cq12.ORIGINAL.replace('@me',me.n3())).split())
    new=rows(cq12.QUERY)
    result=cq12.score(new,me,cq12.truth(raw))
    result.update(original_rows=len(old),revised_rows=len(new))
    return folder.name,result

def compare(pair):
    old,new=pair
    assert digest(old/'plan.json')==digest(new/'plan.json')
    old_rows,new_rows=[load(path/'responses.json') for path in pair]
    del old_rows['12'],new_rows['12']
    assert old_rows==new_rows,old.name
    # Compare exact quads in the two histories, including unqueried records.
    remaining=set((new/'history.nq').read_bytes().splitlines())
    for line in (old/'history.nq').read_bytes().splitlines():
        remaining.remove(line)
    counts=Counter()
    for line in remaining:
        _,pred,rest=line.split(b' ',2)
        graph=rest.rsplit(b' ',2)[1]
        if pred in cq12.HIDDEN:
            assert line.endswith(cq12.PRIVATE)
        counts[graph.decode()+' '+pred.decode()]+=1
    return old.name,dict(counts)

def totals(rows):
    counts=Counter()
    for item in rows.values():
        counts["old_query"]+=int(item["original_rows"]>0)
        for key in ("confirmed","visible"):
            for domain in ("food","entertainment"):
                for name,flag in item[key][domain].items():
                    counts[f"{key}_{domain}_{name}"]+=int(flag)
            for name in ("either","both"):
                counts[f"{key}_{name}"]+=int(item[key][name])
    return dict(counts)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before',type=Path)
    parser.add_argument('after',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--workers',type=int,default=3)
    parser.add_argument('--baseline-only',action='store_true')
    args=parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    before,after=args.before,args.after
    if before.name==after.name:
        parser.error("Use distinct directory names for the two releases")
    olds=sorted(p.parent for p in before.glob('long*/receipt.json'))
    assert len(olds)==100
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        base=dict(pool.map(baseline,olds))
        write(args.out/'before-retested.json',base)
        if args.baseline_only:
            print(totals(base))
            return
        for name in ('draws.json','longitudinal.yaml','cohort.yaml','settings-source.yaml','social-settings.yaml',
                     'links.nq','link-plan.json','shared-checks.json'):
            assert digest(before/name)==digest(after/name),name
        news=[after/p.name for p in olds]
        diffs=dict(pool.map(compare,zip(olds,news)))
        write(args.out/'additions.json',diffs)
    new={p.name:load(p/'preference-audit.json') for p in news}
    summary={}
    for folder,scores in ((before,base),(after,new)):
        run=load(folder/'coverage-run.json')
        coverage=run["individual"]
        coverage['2']=dict(eligible=run['shared_events']['expected'],criterion_met=run['shared_events']['exact'])
        # Historical releases have only the joint diagnostic. Never relabel
        # this as either of the domain-specific coverage rates.
        coverage.pop('12', None)
        diagnostic = dict(people=len(scores), confirmed_both=totals(scores)['confirmed_both'])
        summary[folder.name]=dict(coverage=coverage,cq12=totals(scores),joint_diagnostic=diagnostic)
    write(args.out/'paired-summary.json',summary)
    print(json.dumps({k:v['cq12'] for k,v in summary.items()},indent=2))

if __name__=='__main__':
    main()
