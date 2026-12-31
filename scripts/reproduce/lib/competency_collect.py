#!/usr/bin/env python3
"""Collect the observed values for E1, E5 and E7 from FRESH driver outputs.

Inputs are the directories written by competency_questions.sh:
  --run      PKG-100 pipeline run (base/ and social/ with per-person folders)
  --cq       output of `study.py cq`
  --initial  optional pre-catalogue ("initial release") run, linked and audited
  --traces   stored initial-release traces (shipped data; the E5-074 count has no driver)
Output: {claim_id: observed_value}. One function per claim group. Class (a) claims,
which no committed driver computes, are computed here from the generated data.
"""
import argparse
import ast
import csv
import json
import re
from collections import Counter
from pathlib import Path

import yaml

LINE = re.compile(rb"^(<[^>]*>) (<[^>]*>) (.*) (<[^>]*>) \.$")
PRIV, OBS = b"<https://w3id.org/synthpkg/graph/private_truth>", b"<https://w3id.org/synthpkg/graph/observed_pkg>"
HAS_DIET = b"<https://w3id.org/synthpkg/hasDietaryPreference>"
HAS_INT = b"<https://w3id.org/llm-persona#hasInterest>"
TARGET = b"<https://w3id.org/llm-persona#preferenceTarget>"
LABEL = b"<http://www.w3.org/2004/02/skos/core#prefLabel>"


def jload(path):
    return json.loads(Path(path).read_text())


def persons(root):
    return sorted(p for p in Path(root).glob("long*") if (p / "plan.json").exists())


def span(pair):
    return f"{pair[0]}-{pair[1]}"


def change(cohort, kind):
    return next(c for c in cohort["changes"] if c["kind"] == kind)


def period(cohort, kind):
    return [p for p in cohort["periods"] if p["kind"] == kind]


# ---------------------------------------------------------------- configuration facts

def config_facts(run, src):
    """Inputs frozen into the run (cohort.yaml, record_choices.yaml) and the social policy."""
    base = Path(run) / "base"
    cohort = yaml.safe_load((base / "cohort.yaml").read_text())
    catalog = yaml.safe_load((base / "record_choices.yaml").read_text())
    policy = yaml.safe_load((Path(run) / "social" / "social-policy.yaml").read_text())
    own = yaml.safe_load((Path(src) / "make-study/config/longitudinal.yaml").read_text())
    strata = cohort["strata"]
    quota = Counter()
    for s in strata:
        quota[s["profile"]] += s["count"]
    out = {
        "E1-002": f"{cohort['observation']['start'].year}-{cohort['observation']['end'].year}",
        "E1-003": len({s["profile"] for s in strata}),
        "E1-004": f'{policy["relationship_probability"]:.0%}',
        "E5-016": cohort["seed"],
        "E5-013": sum(s["count"] for s in strata
                      if s["profile"] == "healthcare_worker" and s.get("age_range") == [62, 64]),
        "E5-014": span(next(s["age_range"] for s in strata if s.get("age_range"))),
        "E5-082": len(own["profiles"]),
    }
    for cid, name in zip(range(1, 13), ["academic_researcher", "healthcare_worker", "student",
            "frequent_traveler", "parent_caregiver", "remote_employee", "retiree", "freelancer",
            "tradesperson", "entrepreneur", "gig_worker", "expat"]):
        out[f"E5-{cid:03}"] = quota[name]
    for first, kind in ((18, "move"), (21, "job_change"), (24, "retire")):
        c = change(cohort, kind)
        out[f"E5-{first:03}"], out[f"E5-{first + 1:03}"] = c["probability"], span(c["months"])
    for first, kind in ((27, "study"), (30, "treatment"), (33, "vehicle")):
        p = period(cohort, kind)[0]
        out[f"E5-{first:03}"], out[f"E5-{first + 1:03}"] = p["probability"], span(p["months"])
    out["E5-035"] = span(period(cohort, "treatment")[0]["days"])
    out["E5-036"] = span(period(cohort, "vehicle")[0]["days"])
    out["E5-037"] = change(cohort, "retire")["min_age"]
    out["E5-038"] = span(period(cohort, "study")[0]["days"])
    out["E5-039"] = len(period(cohort, "study"))
    hours = policy["work_hours"]
    for cid, key in ((40, "relationship_probability"), (41, "meeting_probability"),
                     (43, "email_probability"), (45, "call_probability")):
        out[f"E5-{cid:03}"] = policy[key]
    for cid, key in ((42, "meeting_count"), (44, "email_count"), (46, "call_count"), (47, "call_seconds")):
        out[f"E5-{cid:03}"] = span(policy[key])
    out["E5-048"] = f"{hours[0]:02}:00-{hours[1]:02}:00"
    dp = catalog["detail_probability"]
    out.update({"E5-069": dp["event"], "E5-070": dp["visit"], "E5-071": dp["transaction"],
                "E5-072": dp["order"], "E5-073": catalog["preference_probability"]})
    return out


# ---------------------------------------------------------------- generation, linking, merge

def generation(run):
    base = Path(run) / "base"
    record = jload(next(base.glob("run-*.json")))
    draws = jload(base / "draws.json")
    applied = Counter(d["kind"] for d in draws if d["status"] == "applied")
    per_person = Counter(d["person"] for d in draws
                         if d["status"] == "applied" and d["kind"] in ("job_change", "retire"))
    rule_based = (record["llm_model"] is None and record["api_calls"] == 0 and record["offline"]
                  and record["method"] == "S")
    cohort = yaml.safe_load((base / "cohort.yaml").read_text())
    country = {"AT": "Austria"}[cohort["locale"]]
    return {
        "E1-001": record["profiles"], "E5-015": record["profiles"],
        "E1-040": f"{country}, {'rule-based' if rule_based else 'not rule-based'}",
        "E5-017": applied["move"], "E5-020": applied["job_change"], "E5-023": applied["retire"],
        "E5-026": applied["study"], "E5-029": applied["treatment"], "E5-032": applied["vehicle"],
        "E5-081": f"{sum(1 for n in per_person.values() if n > 1)} persons with more than one",
    }


def social(run):
    root = Path(run) / "social"
    link, merge, pairs = jload(root / "link-run.json"), jload(root / "merge-run.json"), jload(root / "pair-counts.json")
    audit = jload(root / "social-audit.json")["summary"]
    valid = jload(root / "validation-run.json")
    return {
        "E1-005": f"{merge['quads'] / 1e6} million",
        "E1-006": f"{merge['named_graph_sizes']['observed_pkg'] / 1e6} million",
        "E1-038": len(merge["named_graph_sizes"]),
        "E1-022": link["meetings"], "E1-025": link["by_mode"]["in_person"],
        "E1-024": audit["flagged_meetings"], "E5-076": audit["flagged_meetings"],
        "E1-034": audit["social_shacl_results"],
        "E1-033": valid["conforms"] if valid["violations"] == 0 else f"{valid['conforms']} ({valid['violations']} violations)",
        "E5-075": (f"{valid['conforms']} + conforms"
                   if valid["violations"] == 0 and audit["social_shacl_conforms"] else "violations"),
        "E5-049": pairs["eligible_pairs"], "E5-050": pairs["eligible_intervals"],
        "E5-051": pairs["selected_intervals"], "E5-052": pairs["selected_pairs"],
        "E5-053": pairs["selected_intervals"] - pairs["selected_pairs"],
        "E5-054": pairs["pairs_with_meetings"], "E5-055": pairs["pairs_with_communications_only"],
        "E5-056": pairs["pairs_without_interactions"],
        "E5-057": link["communications"]["email"], "E5-058": link["communications"]["call"],
    }


# ---------------------------------------------------------------- coverage, CQ12

def eligibility(folder, media):
    """(has non-omnivore dietary target, has an observed interest in the media catalogue)."""
    objs, label = {}, {}
    for line in (folder / "history.nq").read_bytes().splitlines():
        m = LINE.match(line)
        if not m:
            continue
        s, p, o, g = m.groups()
        if p in (HAS_DIET, HAS_INT, TARGET) and g in (PRIV, OBS):
            objs.setdefault((s, p, g), []).append(o)
        elif p == LABEL:
            label[s] = o.decode().split('"')[1].lower()
    diet = False
    for (s, p, g), nodes in objs.items():
        if p == HAS_DIET and g == PRIV:
            for node in nodes:
                diet |= any(label.get(t) not in (None, "omnivore") for t in objs.get((node, TARGET, PRIV), []))
    interest = False
    for (s, p, g), nodes in objs.items():
        if p == HAS_INT and g == OBS:
            for node in nodes:
                interest |= any(label.get(t) in media for t in objs.get((node, TARGET, OBS), []))
    return diet, interest


def coverage(run):
    root = Path(run) / "social"
    cov = jload(root / "coverage-run.json")
    ind, shared = cov["individual"], cov["shared_events"]
    folders = persons(root)
    per = {f.name: jload(f / "coverage.json") for f in folders}
    audits = [jload(f / "preference-audit.json") for f in folders]
    media = {t for group in yaml.safe_load((root / "record_choices.yaml").read_text())["media"].values() for t in group}
    flags = [eligibility(f, media) for f in folders]
    n_diet, n_ent = sum(d for d, _ in flags), sum(i for _, i in flags)

    def total(view, domain, key):
        return sum(a[view][domain][key] for a in audits)

    cq = lambda n: f"{ind[str(n)]['criterion_met']}/{ind[str(n)]['eligible']}"
    fail = lambda n: sum(1 for c in per.values() if str(n) in c and not c[str(n)]["criterion_met"])
    conf_food, conf_ent = total("confirmed", "food", "paired"), total("confirmed", "entertainment", "paired")
    vis_ent = total("visible", "entertainment", "paired")
    exact_cqs = {int(n) for n in ind if any(c[n]["reference"] for c in per.values() if n in c)}
    shortfall = sum(1 for n in ind if n != "12" and ind[n]["criterion_met"] < ind[n]["eligible"])
    out = {
        "E1-008": cq(1), "E1-009": f"{shared['exact']}/{shared['expected']}", "E1-010": cq(3),
        "E1-011": cq(4), "E1-012": cq(5), "E1-013": cq(6), "E1-014": cq(7), "E1-015": cq(8),
        "E1-016": cq(9), "E1-017": cq(10), "E1-018": cq(11),
        "E1-019": f"{conf_food}/{n_diet}", "E1-020": f"{conf_ent}/{n_ent}",
        "E1-021": ind["1"]["eligible"], "E1-023": ind["3"]["eligible"],
        "E1-026": fail(4), "E1-027": fail(10), "E1-028": fail(11),
        "E1-029": conf_food, "E1-030": vis_ent - conf_ent, "E1-041": n_ent - vis_ent, "E1-042": n_ent - conf_ent, "E1-031": n_ent, "E1-032": conf_ent,
        "E1-036": shortfall + (1 if conf_ent < n_ent else 0),
        "E1-039": ("all matched" if ind["1"]["criterion_met"] == ind["1"]["eligible"]
                   and ind["3"]["criterion_met"] == ind["3"]["eligible"]
                   and shared["exact"] == shared["expected"] else "mismatch"),
        "E5-059": n_diet, "E5-060": f"{conf_food}/{n_diet}", "E5-061": f"{vis_ent}/{n_ent}",
        "E5-062": len(folders) - n_diet, "E5-063": len(folders) - n_ent, "E5-064": n_ent - vis_ent,
        "E5-065": vis_ent - conf_ent, "E5-066": total("confirmed", "food", "calendar_pair"),
        "E5-067": total("confirmed", "entertainment", "online_pair"),
        "E5-068": total("confirmed", "entertainment", "card_pair"),
        "E5-077": ("CQ1-CQ3" if exact_cqs == {1, 3} and shared["expected"] else sorted(exact_cqs)),
        "E5-078": sum(a["original_rows"] for a in audits),
    }
    out["E1-007"] = len([n for n in ind if n != "2"]) + (1 if shared else 0)
    return out


# ---------------------------------------------------------------- initial (pre-catalogue) release

def initial_release(run, initial, traces_file):
    """E5-074 from the stored traces; E5-079/E5-080 by comparing a regenerated pre-catalogue run."""
    traces = jload(traces_file)  # stored trace of the initial release; PKG-100.zip hash is verified by the script
    out = {"E5-074": sum(1 for t in traces.values()
                         if t["ent_same_preference_purchase_and_activity_or_visit"] > 0)}
    if initial is None:
        return out
    new, old = persons(Path(run) / "social"), persons(Path(initial))
    same_plans = all(jload(a / "plan.json") == jload(b / "plan.json") for a, b in zip(new, old))
    same = len(new) == len(old) == 100 and same_plans
    for a, b in zip(new, old):
        ra, rb = jload(a / "responses.json"), jload(b / "responses.json")
        same &= all(ra[n]["rows"] == rb[n]["rows"] and ra[n]["reference"] == rb[n]["reference"]
                    for n in ra if n != "12")
    out["E5-079"] = "unchanged" if same else "changed"
    pairs = 0
    for f in old:
        v = jload(f / "preference-audit.json")["visible"]
        pairs += sum(v[d]["paired"] for d in ("food", "entertainment"))
    out["E5-080"] = pairs
    return out


# ---------------------------------------------------------------- E7 (four-person scenario)

def scenario_table(repo):
    """The perturbation table literal in competency.scenario_tests (input values, read by AST)."""
    tree = ast.parse((Path(repo) / "experiments/make/journal/competency.py").read_text())
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "scenario_tests")
    assign = next(n for n in ast.walk(fn) if isinstance(n, ast.Assign)
                  and getattr(n.targets[0], "id", None) == "scenarios")
    return {row[0]: row for row in ast.literal_eval(assign.value)}


def scenario(cq, repo):
    from rdflib import RDF, Graph, URIRef
    cq, repo = Path(cq), Path(repo)
    summary = jload(cq / "summary.json")
    demo = jload(repo / "privpkg/timeline/demo.json")
    plan = jload(repo / "experiments/make/observation-plan.json")
    g = Graph().parse(cq / "evidence.ttl", format="turtle")
    iri = lambda local: URIRef("https://w3id.org/synthpkg/" + local)
    kinds = lambda cls: set(g.subjects(RDF.type, iri(cls)))
    people = set(g.subjects(RDF.type, URIRef("http://xmlns.com/foaf/0.1/Person")))
    graph_periods = {str(x).split("/")[-1] for x in kinds("Period")}
    spec_periods = {p["id"] for p in demo["periods"]}
    csv_rows = list(csv.DictReader((cq / "periods.csv").open()))
    date_rows = [r for r in csv_rows if r["field"] == "date"]
    activities = sum(1 for r in date_rows if URIRef(r["record"]) in kinds("Activity"))
    payments = sum(1 for r in date_rows if URIRef(r["record"]) in kinds("Payment"))
    var = {r["scenario"]: r for r in csv.DictReader((cq / "variation.csv").open())}
    table = scenario_table(repo)
    intended = [r for k, r in var.items() if k != "reference"
                and r["observed_changes"] == r["expected_change"] and r["answers_matching_scenario"] == "12"
                and not r["failed_cqs"] and r["shape_violations"] == "0"]
    controls = list(csv.DictReader((cq / "controls.csv").open()))
    tutorials = {r["case"]: r for r in csv.DictReader((cq / "tutorials.csv").open())}
    yes = lambda b: "Yes" if b else "No"
    out = {
        "E7-001": len(people) if people == {URIRef(f"https://w3id.org/synthpkg/data/history/austria/people/{k}")
                                              for k in demo["people"]} else "mismatch",
        "E7-002": summary["native_triples"], "E7-003": summary["native_exact"],
        "E7-004": summary["added_triples"], "E7-005": summary["generated_triples"],
        "E7-006": summary["generated_exact"], "E1-035": summary["generated_exact"],
        # periods the scenario specifies; each must exist as a period resource in the generated graph
        "E7-007": len(spec_periods) if graph_periods == spec_periods else len(graph_periods),
        "E7-008": next(r["offset"] for r in plan["readings"] if r["id"] == "clinic-observation"),
        "E7-009": table["reading_after_treatment"][3] if "7" == var["reading_after_treatment"]["observed_changes"] else "no effect",
        "E7-010": next(j["paymentLead"] for j in plan["journeys"] if j["id"] == "berlin"),
        "E7-011": table["payment_on_departure"][3] if "11" == var["payment_on_departure"]["observed_changes"] else "no effect",
        "E7-012": len(intended),
        "E7-013": table["alternative_preference"][3] if "12" == var["alternative_preference"]["observed_changes"] else "no effect",
        "E7-014": sum(r["detected"] == "True" for r in controls),
        "E7-015": summary["false_alarms"],
        "E7-016": activities if all(r["ok"] == "True" for r in date_rows) else "date mismatch",
        "E7-017": payments if all(r["ok"] == "True" for r in date_rows) else "date mismatch",
        "E7-028": summary["questions"],
    }
    for cid, case in zip(range(18, 28, 2), ["original", "missing", "concurrent", "both", "outside"]):
        out[f"E7-{cid:03}"] = yes(tutorials[case]["shape_violations"] == "0")
        out[f"E7-{cid + 1:03}"] = yes(tutorials[case]["exact"] == "True")
    out["_E7-007-detail"] = dict(
        specified=len(spec_periods), in_graph=len(graph_periods),
        referenced_by_period_link=len({r["expected"] for r in csv_rows if r["field"].endswith("/period")}),
        unreferenced=sorted(spec_periods - {r["expected"].split("/")[-1] for r in csv_rows
                                             if r["field"].endswith("/period")}))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--src", required=True, help="unpacked frozen code: make-study/ and synthpkg/")
    ap.add_argument("--run", required=True)
    ap.add_argument("--cq", required=True)
    ap.add_argument("--traces", required=True, help="pkg100-release-traces.json shipped in PKG-100.zip")
    ap.add_argument("--initial")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    values = {}
    for part in (config_facts(a.run, a.src), generation(a.run), social(a.run), coverage(a.run),
                 initial_release(a.run, a.initial, a.traces), scenario(a.cq, a.repo)):
        values.update(part)
    detail = values.pop("_E7-007-detail")
    Path(a.out).write_text(json.dumps(dict(sorted(values.items())), indent=1, ensure_ascii=False) + "\n")
    print("E7-007 detail:", detail)


if __name__ == "__main__":
    main()
