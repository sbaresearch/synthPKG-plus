"""Reassess the frozen everyday-life edits. No generation, editing or in-place updates."""
import argparse
import json
import random
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.namespace import RDF

from journal.common import read, save, table
from paired_long.base import P, S, NG, fb, obj
from paired_long.expanded.prepare import sha
from paired_long.pipeline.judge import PROMPT, SCORE, present
from paired100.run import AuditClient


def check(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint(src):
    """Include the released graphs, intermediate graph, all edits and old judgments."""
    files = ("before.nq", "after.nq", "intermediate.nq", "review-input.json",
             "decisions.json", "ratings.json", "text.json", "calendar-applied.json",
             "continuity-applied.json", "judged-text.json", "judged-activities.json")
    return {str((p / f).relative_to(src)): sha(p / f)
            for p in sorted(src.glob("long??/[LR]*/long??")) for f in files}


def order_records(path, nodes):
    """Read dates and seller/category only from the observed graph, including all dates."""
    graph = Graph()
    suffix = b' <' + str(NG["observed_pkg"]).encode() + b'> .'
    wanted = {b'<' + n.encode() + b'>' for n in nodes}
    fields = {b'<' + str(k).encode() + b'>' for k in (S.seller, S.orderDate, P.orderCategory)}
    lines = []
    with path.open('rb') as src:
        for line in src:
            subject, pred, _ = line.split(b' ', 2)
            if subject in wanted and pred in fields and line.rstrip().endswith(suffix):
                lines.append(line.rstrip()[:-len(suffix)] + b' .\n')
    graph.parse(data=b''.join(lines), format="nt")
    result = {}
    for n in nodes:
        row = tuple(str(graph.value(URIRef(n), k, any=False)) for k in
                    (S.orderDate, S.seller, P.orderCategory))
        check("None" not in row, "Missing order evidence")
        result[n] = (date.fromisoformat(row[0][:10]).isoformat(), *row[1:])
    return result


def confirmed_orders(p, items, unchanged_only):
    """Reconstruct the original orders, optionally limiting evidence to unchanged orders."""
    nodes = {n for x in items.values() if x["kind"] == "orders" for n in x["nodes"]}
    orig = order_records(p / "intermediate.nq", nodes)
    final = order_records(p / "after.nq", nodes)
    for x in items.values():
        if x["kind"] == "orders":
            _, seller, category, number, dates = x["data"]
            records = [orig[n] for n in x["nodes"]]
            check(number == len(records) and sorted(r[0] for r in records)[:4] == dates
                  and all(row[1:] == (seller, category) for row in records),
                  "Order evidence mismatch")
    if not unchanged_only:
        return orig
    return {n: row for n, row in orig.items() if row == final[n]}


def prior_orders(entry, stable, withheld):
    # Withhold the target in all analyses. The sensitivity check also withholds other seller edits.
    # A grouped decision can only use orders preceding its earliest affected date.
    cutoff = min(entry["data"][4])
    ids = sorted(n for n, row in stable.items()
                 if row[0] < cutoff and n not in withheld and n not in entry["nodes"])
    by = defaultdict(list)
    for n in ids:
        day, seller, cat = stable[n]
        by[seller, cat].append(day)
    return dict(strictly_before=cutoff,
                columns=["seller", "category", "orders", "first_date", "last_date"],
                other_online_orders=[[seller, cat, len(days), min(days), max(days)]
                                     for (seller, cat), days in sorted(by.items())]), ids


def safe_context(edit, items, actions, stable, withheld):
    ctx = present(edit, items)
    entry = items[edit["key"]]
    sources = []
    if edit["action"] == "retailer":
        ctx['purchase_history'], sources = prior_orders(entry, stable, withheld)
    if "shift" in actions[edit["key"]]:
        ctx.pop("start_hours", None)
    if "companion" in actions[edit["key"]]:
        ctx.pop("guests", None)
    if edit["action"] == "shift":
        # Preserve evidence of actual past timing from other occurrences only.
        a = entry["data"]
        earlier = []
        for key, x in sorted(items.items()):
            if x["kind"] != "routine" or "shift" in actions.get(key, ()):
                continue
            b = x["data"]
            if b[1:3] == a[1:3] and b[5] < a[4] and not set(entry["nodes"]).intersection(x["nodes"]):
                earlier.append(dict(first=b[4], last=b[5], start_hour_counts=b[6]))
                sources.extend(x["nodes"])
        ctx['previous_occurrences_of_same_activity'] = earlier
    return ctx, sources


def cases(p, unchanged_only=False):
    """Regenerate the original pair identities, controls and orientation, independently of scores."""
    root, arm = p.parents[1], p.parent.name
    data = read(p / "review-input.json")
    edits = [x for x in read(p / "decisions.json") if x["applied"]]
    items, history = data['items'], data['summary']
    actions = defaultdict(set)
    withheld = set()
    for x in edits:
        actions[x['key']].add(x['action'])
        if x['action'] == 'retailer':
            withheld.update(items[x['key']]['nodes'])
    stable = confirmed_orders(p, items, unchanged_only) if withheld else {}
    if not unchanged_only:
        withheld.clear()
    for phase in history['phases']:
        for name in ('calls', 'visits', 'online', 'payments'):
            phase.pop(name, None)
    rng = random.Random("plausibility-v1" + str(read(root / 'environment.json')['seed']) + arm)
    pairs = [(str(x['seq']), x, x['before'], x['after']) for x in edits]
    for i, (_, x, a, b) in enumerate(rng.sample(pairs, min(2, len(pairs)))):
        value = rng.choice([a, b])
        pairs.append(('control' + str(i), x, value, value))
    rng.shuffle(pairs)
    for key, x, a, b in pairs:
        flip = 1 - rng.randrange(2)  # 1 indicates that the revised option comes first
        ctx, refs = safe_context(x, items, actions, stable, withheld)
        if x["action"] == "shift":
            def times(v):
                return v if isinstance(v, list) else [v] * ctx["count"]
            a, b = times(a), times(b)
            check(len(a) == len(b), "Different timing formats")
        yield dict(person=p.name, mode=arm, key=key, action=x['action'],
                   control=key.startswith('control'), evidence_ids=refs,
                   question=dict(context=ctx, A=b if flip else a, B=a if flip else b),
                   flip=flip, history=history)


def request(item, reverse):
    q = dict(item['question'])
    if reverse:
        q['A'], q['B'] = q['B'], q['A']
    # No other comparison or control is visible in this stateless request.
    return dict(model=fb.cross.ASTRA, store=False, max_output_tokens=2300,
                instructions=PROMPT, reasoning=dict(effort='low'),
                input=json.dumps(dict(history=item['history'], questions={'q0': q}),
                                 sort_keys=True, ensure_ascii=False, separators=(',', ':')),
                text={'format':dict(type='json_schema', name='history_preference',
                                    strict=True, schema=obj(q0=SCORE))})


def plan(src, unchanged_only=False):
    result = []
    for p in sorted(src.glob('long??/[LR]*/long??')):
        old = read(p / 'ratings.json')
        cohort = list(cases(p, unchanged_only))
        check({x['key'] for x in cohort} == set(old), 'Unmatched case keys')
        for x in cohort:
            # Never use the original votes or explanations to prepare the new model inputs.
            check(x['control'] or old[x['key']]['votes'][0]['first'] ==
                  ('after' if x['flip'] else 'before'), 'Presentation order mismatch')
        result.extend(cohort)
    return result


def run_item(item, api, out):
    path = out / 'calls' / item['person'] / item['mode'] / item['key']
    api.local.step = 'history_preference'
    check((item["question"]["A"] == item["question"]["B"]) == item["control"],
          "Identical pair marked as a revision or invalid control")
    votes = []
    # Swapping identical alternatives produces the very same request.
    for turn in range(1 if item['control'] else 2):
        api.local.root = path / str(turn)
        api.local.root.mkdir(parents=True, exist_ok=True)
        answer = api.call(request(item, turn))['q0']
        check(answer['preference'] in ('A','B','equal','uncertain'), 'Invalid response')
        order = ('after','before') if item['flip'] ^ turn else ('before','after')
        preferred = dict(zip(('A','B'), order)).get(answer['preference'], answer['preference'])
        votes.append(dict(first=order[0], preferred=preferred, reason=answer['why']))
        save(api.local.root / 'answer.json', answer)
    result = dict(preference=votes[0]['preferred'] if len({v['preferred'] for v in votes}) == 1
                  else 'disagreement', votes=votes)
    save(path / 'rating.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--unchanged-orders-only', action='store_true',
                        help='Sensitivity check excluding earlier orders revised elsewhere.')
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--limit', type=float, default=5.0)
    args = parser.parse_args()
    src, out = args.source.resolve(), args.out.resolve()
    check(src.is_dir() and not out.is_relative_to(src) and not src.is_relative_to(out),
          'Use separate input and output directories')
    check(0 < args.limit <= 5 and 1 <= args.workers <= 6, 'Unsafe budget or worker count')
    checksums = fingerprint(src)
    todo = plan(src, args.unchanged_orders_only)
    check(todo, 'No assessments to run')
    config = dict(model=fb.cross.ASTRA, prompt=PROMPT, inputs=checksums, cases=todo)
    frozen = out / 'plan.json'
    if frozen.exists():
        check(read(frozen) == config, 'Changed source or protocol. Use a fresh output directory')
    else:
        save(frozen, config)
    print('Assessments:', Counter('identical' if i['control'] else i['action'] for i in todo),
          'history bytes:', sum(len(request(i,0)['input'].encode()) *
                                (1 if i['control'] else 2) for i in todo), flush=True)
    if args.prepare:
        return
    fb.CAP = args.limit
    meter = fb.Meter(out / 'provider', args.live)
    api = AuditClient(meter)
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(lambda i: run_item(i, api, out), todo))
    check(checksums == fingerprint(src), 'Frozen inputs changed')
    rows = []
    for x, result in zip(todo, results):
        p = src / x['person'] / x['mode'] / x['person']
        old = read(p / 'ratings.json')[x['key']]
        rows.append(dict(person=p.name, mode=x['mode'], key=x['key'],
                         action='control' if x['control'] else x['action'],
                         original_judgment=old['preference'], revised_judgment=result['preference'],
                         original=x['question']['B' if x['flip'] else 'A'],
                         revision=x['question']['A' if x['flip'] else 'B'],
                         context=json.dumps(x['question']['context'], ensure_ascii=False),
                         old_votes=json.dumps(old['votes'], ensure_ascii=False),
                         new_votes=json.dumps(result['votes'], ensure_ascii=False)))
    table(out / 'comparison.csv', rows)
    completed = [e for e in meter.entries if not e["pending"]]
    stats = dict(cases=len(rows), calls=len(completed),
                 unmatched_reservations=len(meter.entries) - len(completed),
                 usd=sum(e['usd'] for e in completed),
                 verified_frozen_files=len(checksums),
                 protocol_sha256=sha(frozen))
    for f in ('original_judgment', 'revised_judgment'):
        stats[f] = {k: Counter(r[f] for r in rows if r['action']==k)
                    for k in sorted({r['action'] for r in rows})}
    save(out / 'outcomes.json', stats)
    print(json.dumps(stats, indent=2))


if __name__ == '__main__':
    main()
