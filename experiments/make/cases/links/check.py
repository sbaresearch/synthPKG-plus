"""Exhaustive controlled check of thread links. Requires Python 3.9+ and RDFLib."""
import json
from collections import Counter
from itertools import permutations
from math import factorial, prod
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF
from rdflib.plugins.sparql import prepareQuery

HERE = Path(__file__).resolve().parent
X = Namespace("https://example.org/fixture/")
S = Namespace("https://schema.org/")
F = Namespace("http://xmlns.com/foaf/0.1/")
T = Namespace("http://rdfs.org/sioc/ns#")
P = Namespace("https://w3id.org/synthpkg/")
QUERY = prepareQuery((HERE / "evidence.rq").read_text(encoding="utf-8"))

# The external key pairs each thread with the event at the same position.
# The original two meetings and original senders match fixture.ttl.
EVENTS = (X.e1, X.e2, X.e3, X.e4, X.e5, X.e6)
THREADS = (X.t7, X.t4, X.t9, X.t2, X.t6, X.t1)
CONTACTS = (X.c2, X.c1, X.c3, X.c4, X.c5, X.c6)


def make_fixture(n, paired):
    graph = Graph().parse(HERE / "fixture.ttl", format="turtle")
    assert set(graph.subject_objects(S.about)) == set(zip(THREADS[:2], EVENTS[:2]))
    assert all(graph.value(THREADS[i], S.sender) == CONTACTS[i] for i in range(2))
    graph.remove((None, S.about, None))
    for i in range(2, n):
        event, thread, person = EVENTS[i], THREADS[i], CONTACTS[i]
        graph.add((X.p, S.knows, person))
        graph.add((person, RDF.type, F.Person))
        graph.add((person, F.name, Literal(f"Contact {i+1}")))
        graph.add((event, RDF.type, S.Event))
        graph.add((event, S.name, Literal("Project meeting")))
        graph.add((event, P.meetingMode, Literal("virtual")))
        graph.add((event, S.attendee, X.p))
        graph.add((event, S.attendee, X.c2))
        graph.add((thread, RDF.type, T.Thread))
        graph.add((thread, S.name, Literal("Meeting notes")))
        graph.add((thread, S.recipient, X.p))
    senders = tuple(CONTACTS[i - i % 2 if paired else i] for i in range(n))
    for thread, sender in zip(THREADS, senders):
        graph.set((thread, S.sender, sender))
    return graph, senders


def check(n, paired):
    graph, key = make_fixture(n, paired)
    flat = set(graph)
    assert not list(graph.query(QUERY))  # This particular join requires a link.
    events, threads = EVENTS[:n], THREADS[:n]
    edge_changes = sender_changes = attendee_changes = 0
    answers = Counter()
    marginal_counts = [Counter() for _ in events]
    swap = None
    for order in permutations(range(n)):  # order[i] is the thread assigned to event i.
        for event, j in zip(events, order):
            graph.set((threads[j], S.about, event))
        assert len(graph) == len(flat) + n
        assert {t for t in graph if t[1] != S.about} == flat
        rows = list(graph.query(QUERY))
        by_event = {row.event: row for row in rows}
        assert len(rows) == n and set(by_event) == set(events)
        assert tuple(by_event[e].thread for e in events) == tuple(threads[j] for j in order)
        actual = tuple(by_event[e].sender for e in events)
        assert actual == tuple(key[j] for j in order)
        answers[actual] += 1
        for i, event in enumerate(events):
            edge_changes += by_event[event].thread != threads[i]
            sender_changes += actual[i] != key[i]
            attendee_changes += by_event[event].attendee != X.c2
            marginal_counts[i][actual[i]] += 1
        if n == 2 and order == (1, 0):
            swap = [str(by_event[e].senderName) for e in events]
            assert swap == (["Nora", "Nora"] if paired else ["Eva", "Nora"])

    # Check every enumerated count independently against the combinatorial result.
    mappings = factorial(n)
    sizes = Counter(key).values()
    multiplicity = prod(factorial(s) for s in sizes)
    assert sum(answers.values()) == mappings
    assert set(answers.values()) == {multiplicity} and answers[key] == multiplicity
    assert edge_changes == (n - 1) * mappings
    assert sender_changes == n * mappings - factorial(n - 1) * sum(s*s for s in sizes)
    assert attendee_changes == 0
    # A flat observer always receives the same input within this condition.
    # Per-event predictions may repeat. The best exact vector is the most common one.
    best_per_event = sum(max(counts.values()) for counts in marginal_counts)
    assert best_per_event == mappings * max(sizes)
    return dict(n=n, senders="paired" if paired else "distinct", mappings=mappings,
                event_answers=n*mappings, changed_thread_answers=edge_changes,
                changed_sender_answers=sender_changes, changed_attendee_answers=attendee_changes,
                unique_sender_vectors=len(answers), unchanged_sender_vectors=answers[key],
                best_flat_correct_senders=best_per_event, best_flat_exact_vectors=max(answers.values()),
                **({"swapped_senders": swap} if swap else {}))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so that verification remains enabled.")
    results = [check(n, paired) for n in range(2, 7) for paired in (False, True)]
    print(json.dumps(results, indent=2))
