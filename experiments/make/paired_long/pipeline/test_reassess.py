"""Blinding, chronology and regression tests for the separate re-assessment."""
import json
from types import SimpleNamespace
from paired_long.pipeline.reassess import prior_orders, safe_context, request, run_item


def test_retailer_evidence_is_past_and_non_target():
    entry = dict(data=[0, 'old', 'books', 2, ['2025-03-01','2025-03-07']],
                 nodes=['first', 'second'])
    records = {
        'other': ('2025-02-28','shop','books'),
        'first': ('2025-03-01','old','books'),
        'second': ('2025-03-07','old','books'),
        'coincident': ('2025-03-01','shop','books'),
        'future': ('2025-03-02','shop','books'),
        'other_changed': ('2025-01-01','shop','books'),
    }
    h, ids = prior_orders(entry, records, {'other_changed'})
    assert ids == ['other']
    assert h['other_online_orders'] == [['shop','books',1,'2025-02-28','2025-02-28']]


def test_two_edits_on_same_event_do_not_reveal_each_other():
    def event(d, hour, name):
        return dict(kind='routine',nodes=[name],data=[
            0,'Lesson','club',1,d,d,{hour:1},{'neighbour':1}])
    items = {'a':event('2025-03-01','10','x'),
             'past':event('2025-02-10','16','y'),
             'future':event('2025-04-02','17','z'),
             'overlap':event('2025-02-10','10','x')}
    actions = {'a':{'companion','shift'}}
    def context(action):
        return safe_context(dict(key='a',events=1,action=action),items,actions,{},set())
    shift, ids = context('shift')
    companion, _ = context('companion')
    assert ids == ['y']
    assert 'guests' not in shift and 'neighbour' not in json.dumps(shift)
    assert 'start_hours' not in companion
    assert shift['previous_occurrences_of_same_activity'][0]['start_hour_counts']=={'16':1}


def item():
    return dict(person='person', mode='Rule', key='4', action='retailer',
                control=False, flip=1, history={'country':'AT'},
                question={'A':'new seller','B':'old seller','context':{'category':'books'}})


def test_one_pair_per_independent_prompt():
    x = item()
    turn0, turn1 = [json.loads(request(x,i)['input']) for i in [0,1]]
    assert turn0['history'] == turn1['history']
    assert list(turn0['questions']) == list(turn1['questions']) == ['q0']
    assert 'mode' not in str(turn0) and 'Rule' not in str(turn0)
    a, b = [v['questions']['q0'] for v in (turn0,turn1)]
    assert a['A'] == b['B'] and a['B'] == b['A'] and a['context']==b['context']


def test_position_bias_is_not_an_improvement(tmp_path):
    api = SimpleNamespace(local=SimpleNamespace(),
                          call=lambda _: {'q0':dict(preference='A',why='test')})
    assert run_item(item(), api, tmp_path)['preference']=='disagreement'


def test_counterbalanced_votes_decode_to_the_correct_version(tmp_path):
    def choose(r):
        q = json.loads(r['input'])['questions']['q0']
        return {'q0':dict(preference='A' if q['A']=='new seller' else 'B', why='test')}
    api = SimpleNamespace(local=SimpleNamespace(), call=choose)
    assert run_item(item(), api, tmp_path)['preference']=='after'
    flipped = item()
    flipped.update(flip=0, question=dict(A='old seller', B='new seller', context={}))
    assert run_item(flipped, api, tmp_path)['preference']=='after'


def test_identical_control_has_one_distinct_orientation(tmp_path):
    api = SimpleNamespace(local=SimpleNamespace(),
                          call=lambda _: {'q0':dict(preference='equal',why='test')})
    x = item()
    x['control'] = True
    x['question']['B'] = x['question']['A']
    r = run_item(x, api, tmp_path)
    assert r['preference']=='equal' and len(r['votes'])==1
