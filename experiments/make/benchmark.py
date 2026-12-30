"""Time offline graph generation and compare each run with the actual pilot outputs.
Use python experiments/make/run.py benchmark from the checkout root.
"""
import csv, json, os, sys, platform, statistics, time, gc, tempfile
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
from rdflib import Graph
HERE=Path(__file__).resolve().parent
OUT=Path(sys.argv[1]).resolve() if __name__=="__main__" else None
BASE=HERE.parents[1]
RUN=Path(os.environ.get('MAKE_PILOT_DATA', HERE/'data'))
sys.path.insert(0,str(BASE))
os.environ['SYNTHPKG_NO_DOTENV']='1'
os.environ['SYNTHPKG_ALLOW_NO_OSM']='1'
from privpkg import offline
offline.activate()
from privpkg.config.generation_config import DEFAULT_GEN_CONFIG as gc_default
from privpkg.config.locale_config import get_locale
from privpkg.generator.main import generate
from privpkg.generator.social_routines import history_options
from privpkg.generator.personas import PersonaFactory

def setup(spec):
    arch=spec['template']
    cfg=replace(gc_default, timeline=dict(gc_default.timeline,anchor_date='2026-01-01',persona_offset_max_days=0,birthday_base_year=2026,window_days=365),age_ranges={**gc_default.age_ranges,arch:[spec['age'],spec['age']]})
    cfg=history_options(cfg, routines=True, persistent=True, venues=True)
    with patch('privpkg.generator.personas._osm_grounded_locations',return_value=(None,None,{})):
        p=PersonaFactory(seed=spec['S_seed'],locale_config=get_locale('US'),generation_config=cfg).generate(arch)
    assert p.age==spec['age'] and p.job_title==spec['S_title'] and p.city==spec['S_city']
    return p

def run(spec):
    name="S"+str(spec['id'])
    p=setup(spec)
    with tempfile.TemporaryDirectory() as temp:
        dest=Path(temp)/name
        gc.collect()
        t0=time.perf_counter()
        generate(output_dir=dest,personas=[p],sensor_days=365,seed=spec['S_seed'],use_llm_narrative=False,use_llm_realism=False,refine_iters=0,strict_offline=True,workers=1)
        elapsed=time.perf_counter()-t0
        assert (dest/'dataset.nq').read_bytes()==(RUN/name/'dataset.nq').read_bytes(),name+' dataset differs'
        return elapsed
if __name__=='__main__':
    manifest=json.loads((HERE/'external'/'manifest.json').read_text())
    print(platform.platform(),sys.version,flush=True)
    results={}
    for s in manifest:
        name='S'+str(s['id'])
        results[name]={'profile':name,'seed':s['S_seed'],'observed_triples':len(Graph().parse(RUN/name/'observed_pkg.ttl')),'warm_up_s':run(s)}
        print('warmup',results[name],flush=True)
    for rep in range(5):
        seq=manifest[rep%3:]+manifest[:rep%3]
        for s in seq:
            name='S'+str(s['id'])
            elapsed=run(s)
            results[name][f'repetition_{rep+1}_s']=elapsed
            print(name,rep+1,elapsed,flush=True)
    for data in results.values():
        data['median_s']=statistics.median(data[f'repetition_{i+1}_s'] for i in range(5))
    with (OUT/'timing.csv').open('w') as f:
        writer=csv.DictWriter(f, fieldnames=results['S1'].keys())
        writer.writeheader();writer.writerows(results.values())
    print(results,flush=True)
