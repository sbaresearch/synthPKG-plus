#!/usr/bin/env python3
"""Collect E8 observed values from freshly produced controlled-experiment outputs.

Inputs are the outputs of the three offline drivers (domain_check, employment/reproduce.py,
links/check.py); every value is derived from them, nothing is read from the expected file.
"""
import argparse
import importlib.util
import json
from collections import Counter
from datetime import date
from math import factorial
from pathlib import Path

from rdflib import Graph, Namespace

S = Namespace("https://schema.org/")
D = Namespace("https://example.org/history/")


def ratio(wrong, total):
    return f"{wrong}/{total}"


def employment(case):
    res = json.loads((case / "results.json").read_text())
    versions = sorted(k for k, v in res.items() if isinstance(v, dict) and "answers" in v)
    graph = Graph().parse(case / "original.ttl", format="turtle")
    start = {str(s).rsplit("/", 1)[-1]: v.toPython() for s, v in graph.subject_objects(S.startDate)}
    reviews = [e for e in graph.subjects(S.name, None)
               if str(graph.value(e, S.name)) == "Internal team review"]
    rev_dates = sorted(graph.value(e, S.startDate).toPython() for e in reviews)
    change = date.fromisoformat(res["dated"]["answers"]["C1"][1].split("|")[0])
    before = sum(d < change for d in rev_dates)
    after = len(rev_dates) - before

    def wrong(v):
        rows = res[v]["answers"]["C5"]
        early = sum(start[r.split("|")[0]] < change for r in rows)
        return ratio(early, before), ratio(len(rows) - early, after)

    out = {}
    out["E8-010"] = f"{min(rev_dates).year}-{max(rev_dates).year}"
    out["E8-011"] = change.isoformat()
    out["E8-012"] = res["dated"]["answers"]["C1"][3].split("|")[0]
    # monthly day-of-month: invitation (thread dateCreated), review (event startDate), salary (orderDate)
    ev = reviews[0]
    thread = next(t for t in graph.subjects(S.about, ev))
    salary = {str(o.toPython())[:7]: o.toPython() for o in graph.objects(None, S.orderDate)}
    ym = str(graph.value(ev, S.startDate))[:7]
    out["E8-013"] = "/".join(str(x.toPython().day if hasattr(x, "toPython") else x.day) for x in
                             (graph.value(thread, S.dateCreated), graph.value(ev, S.startDate), salary[ym]))
    out["E8-014"] = len(res["global"]["answers"]["C5"]) + len(res["original"]["answers"]["C5"])
    d = date.fromisoformat(res["dated"]["answers"]["C6"][0].split("|")[0])
    out["E8-015"] = f"{d.day} {d.strftime('%B %Y')}"
    (out["E8-016"], out["E8-017"]) = wrong("original")
    (out["E8-018"], out["E8-019"]) = wrong("global")
    (out["E8-020"], out["E8-021"]) = wrong("dated")
    out["E8-022"] = res["original"]["subject_errors_before_after"][1]
    out["E8-023"] = len(res["dated"]["answers"])
    out["E8-024"] = len(versions)
    out["E8-025"] = out["E8-026"] = len(res["controls"]["faults"])
    out["E8-031"] = f"{sum(not res[v]['profile_flags'] for v in versions)} conformant"
    pairs = {res[v]["correct_sender_thread_pairs"] for v in versions}
    out["E8-032"] = pairs.pop() if len(pairs) == 1 else "differs"
    return out


def links(case):
    rows = json.loads((case / "results.json").read_text())
    spec = importlib.util.spec_from_file_location("links_check", case / "check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ns = [r["n"] for r in rows]
    paired2 = next(r for r in rows if r["n"] == 2 and r["senders"] == "paired")
    assert paired2["changed_thread_answers"] > 0
    _, senders = mod.make_fixture(2, True)
    out = {
        "E8-027": f"{min(ns)}-{max(ns)}",
        "E8-028": max(Counter(senders).values()),
        "E8-029": "n!" if all(r["mappings"] == factorial(r["n"]) for r in rows) else "differs",
        "E8-030": f"{paired2['changed_sender_answers']} changed senders",
    }
    extra = {"mappings_total": sum(r["mappings"] for r in rows),
             "meeting_answers_total": sum(r["event_answers"] for r in rows)}
    return out, extra


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--domains", required=True)
    ap.add_argument("--employment", required=True)
    ap.add_argument("--links", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    dom = json.loads(Path(a.domains).read_text())
    prof = dom["profiles"]
    obs = lambda p: sum(v["observed"] > 0 for v in prof[p]["triples_per_projection"].values())
    out = {
        "E8-001": len(dom["declared"]), "E8-002": len(prof), "E8-003": dom["seed"],
        "E8-004": dom["sensor_days"], "E8-005": len(dom["active_across_profiles"]),
        "E8-006": obs("student"), "E8-007": obs("parent_caregiver"), "E8-008": obs("retiree"),
        "E8-009": sum(bool(p["observed_shapes"]) for p in prof.values()),
    }
    out.update(employment(Path(a.employment)))
    lk, extra = links(Path(a.links))
    out.update(lk)
    out = dict(sorted(out.items()))
    out["extra"] = extra
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
