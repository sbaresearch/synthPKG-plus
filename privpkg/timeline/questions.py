"""Run the same numbered, person-bound queries for every linked history."""
import csv
from collections import defaultdict

from rdflib import URIRef
from rdflib.plugins.sparql import prepareQuery

from privpkg.namespaces import DATA_ROOT
from .generate import _dates
from .model import check, query_paths


def applicable(data):
    """Select cases before looking at the generated records. No answer is inferred here."""
    first, last, periods = check(data)
    for person in data["people"]:
        active = [p for p in periods if p.owner == person and p.start <= last and first <= p.last]
        by_kind = defaultdict(list)
        for p in active:
            by_kind[p.kind].append(p)

        def scheduled(p, day):
            return _dates(max(first, p.start), min(last, p.last), day, weekdays=True)

        jobs, homes = by_kind["job"], by_kind["residence"]
        tests = {2, 4}
        if any(p.covers(last) and p.data.get("workMode") for p in jobs):
            tests.add(1)
        if any("interest" in p.data for p in active):
            tests.add(3)
        if homes:
            tests.update((5, 16))
        if any("monthly" in p.data for p in jobs + by_kind["retirement"]):
            tests.add(6)
        # This scenario language does not supply medication or measurement facts (CQ7/8).
        if any(True for p in jobs for _ in scheduled(p, 12)):
            tests.add(9)
        if any(True for p in by_kind["study"] for _ in scheduled(p, 8)):
            tests.add(10)
        if any(h.covers(d) for p in jobs if p.data.get("workMode") != "remote"
               for d in scheduled(p, 16) for h in homes):
            tests.add(11)
        for kind, number in (("care", 12), ("club", 13), ("hobby", 13),
                             ("treatment", 14), ("retirement", 15)):
            if by_kind[kind]:
                tests.add(number)
        homes = sorted(homes, key=lambda x: x.start)
        if any(a.data["tenure"] == "owner" and a.data["asset"] != b.data["asset"]
               for a, b in zip(homes, homes[1:])):
            tests.add(17)
        if any(data["assets"][p.data["asset"]]["kind"] == "car" for p in by_kind["ownership"]):
            tests.add(18)
        yield URIRef(f"{DATA_ROOT}history/{data['id']}/people/{person}"), tests


def run_queries(public, data, folder):
    """Keep empty and inapplicable answers visible without calling them failures."""
    individuals = list(applicable(data))
    counts = {}
    with (folder / "coverage.csv").open("w", newline="", encoding="utf-8") as audit:
        log = csv.writer(audit)
        log.writerow(["question", "persona", "applicable", "executed", "rows"])
        for number, path in enumerate(query_paths(), 1):
            query = prepareQuery(path.read_text(encoding="utf-8"))
            count = 0
            with (folder / f"{path.stem}.csv").open("w", newline="", encoding="utf-8") as out:
                writer = csv.writer(out)
                for i, (person, tests) in enumerate(individuals):
                    results = public.query(query, initBindings={"persona": person})
                    cols = [str(x) for x in results.vars if str(x) != "persona"]
                    if i == 0:
                        writer.writerow(["persona", *cols])
                    rows = list(results)
                    for row in rows:
                        writer.writerow([person, *(row[c] for c in cols)])
                    log.writerow([f"CQ{number}", person, number in tests, True, len(rows)])
                    count += len(rows)
            counts[path.stem] = count
    return counts
