#!/usr/bin/env python3
"""Collect the observed values for E3 (LLM-guided refinement on PKG-6x4) from FRESH outputs.

Inputs written by refinement.sh:
  --replay   offline replay of PKG-6x4 (frozen code, stored GPT-5.4 mini responses):
             <replay>/long0N/{Rule,LLM}/long0N/*.json|*.nq and <replay>/results/*.csv
  --assess   offline replay of the independent reassessment (stored GPT-6.3 Astra / Claude Opus 5.6
             responses): history.csv, edits.csv, controls.csv, run-cost.csv, assessment/comparisons.csv
  --coordinated  PKG-6x4-coordinated.zip (the 24 released graphs)
Output: {claim_id: observed_value}. Every value is computed here; none is copied from the paper.
Judgments: after = revised preferred, before = original preferred, anything else = no preference.
"""
import argparse
import csv
import glob
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from daily_life_collect import PEOPLE  # noqa: E402  (person order of the paper's tables)

MODES = ("Rule", "LLM")
ABOUT = b"<https://schema.org/about>"
EMAIL = b"<https://w3id.org/synthpkg/emailCategory>"
VISIT = b"<https://w3id.org/synthpkg/hasLocationVisit>"
SENDER = b"<https://schema.org/sender>"
OBSERVED = b"<https://w3id.org/synthpkg/graph/observed_pkg>"


def rows(path):
    return list(csv.DictReader(Path(path).open(encoding="utf-8-sig", newline="")))


def jread(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def split3(preferences):
    """(revised, original, no preference) from a list of judgments."""
    c = Counter(preferences)
    return c["after"], c["before"], len(preferences) - c["after"] - c["before"]


def histories(replay):
    return sorted(Path(p) for p in glob.glob(str(replay / "long0*/*/long0*")))


def link_counts(folder):
    """Links (visit / message -> meeting) pointing at the changed meetings, before and after refinement."""
    iri = {e["id"]: e["iri"] for e in jread(folder / "events-before.json")}
    changed = jread(folder / "changes.json")
    nodes = {f"<{iri[c['id']]}>".encode() for c in changed}
    side = {}
    for stage in ("before", "after"):
        email, visit, about, sender = set(), set(), set(), {}
        for line in (folder / f"{stage}.nq").read_bytes().splitlines():
            if OBSERVED not in line:
                continue
            s, p, o = line.split(b" ", 3)[:3]
            if p == EMAIL:
                email.add(s)
            elif p == VISIT:
                visit.add(o)
            elif p == ABOUT and o in nodes:
                about.add((s, o))
            elif p == SENDER:
                sender[s] = o
        side[stage] = (email, visit, about, sender)
    kept = side["before"][2] & side["after"][2]
    email, visit = side["before"][:2]
    updated = sum(1 for s in {s for s, _ in kept} if side["before"][3].get(s) != side["after"][3].get(s))
    return dict(changed=len(changed), before=len(side["before"][2]), after=len(side["after"][2]), kept=len(kept),
                senders=updated,
                messages=sum(1 for s, _ in kept if s in email), visits=sum(1 for s, _ in kept if s in visit))


def collect(replay, assess, coordinated):
    replay, assess = Path(replay), Path(assess)
    out = {}
    res = replay / "results"
    graphs, messages, calendar = rows(res / "graphs.csv"), rows(res / "messages.csv"), rows(res / "calendar.csv")
    trans = rows(res / "transitions.csv")
    hist = rows(assess / "history.csv")            # reassessed (preferred_* from the independent judge)
    edits = rows(assess / "edits.csv")
    comp = [x for x in rows(assess / "assessment/comparisons.csv") if x["action"] != "control"]
    controls = rows(assess / "controls.csv")
    cost = rows(assess / "run-cost.csv")
    folders = histories(replay)
    people = sorted({h["person"] for h in hist})
    assert len(folders) == 12 and len(hist) == 12 and len(graphs) == 24, "unexpected cohort"

    # --- size of the study
    out["E3-001"] = len(people)
    out["E3-002"] = len({(h["person"], h["mode"]) for h in hist})
    out["E3-003"] = len(graphs)
    versions = Counter(g["person"] for g in graphs)
    assert len(set(versions.values())) == 1, "unequal number of versions per person"
    out["E3-004"] = versions[people[0]]
    quads, observed = sum(int(g["quads"]) for g in graphs), sum(int(g["observed_pkg"]) for g in graphs)
    # cross-check the pipeline's count against the lines of the replayed files
    for g in graphs:
        n = sum(1 for _ in (replay / g["person"] / g["mode"] / g["person"] / f"{g['stage']}.nq").open("rb"))
        assert n == int(g["quads"]), f"quad count mismatch {g['person']} {g['mode']} {g['stage']}"
    out["E3-006"], out["E3-007"] = quads, observed
    with zipfile.ZipFile(coordinated) as z:
        out["E3-008"] = sum(bool(re.fullmatch(r"long0\d/(Rule|LLM)/(before|after)\.nq", n)) for n in z.namelist())
    out["E3-009"] = len(glob.glob(str(replay / "long0*/*/long0*/unchanged.nq"))) + \
        len(glob.glob(str(replay / "long0*/*/long0*/first_only.nq")))

    # --- consistency
    by_hist = {}
    for g in graphs:
        by_hist.setdefault((g["person"], g["mode"]), []).append(int(g["violations"]))
    out["E3-010"] = sum(1 for v in by_hist.values() if len(v) == 2 and not any(v))
    audits = {st: [jread(f / f"{st}-audit.json") for f in folders] for st in ("before", "final")}
    overlaps = sum(int(h[k]) for h in hist for k in
                   ("timed_call_activity_overlaps", "call_journey_overlaps", "call_call_overlaps"))
    overlaps += sum(len(a["behavioural"]["overlaps"]) for a in audits["before"])  # timed calendar activities
    overlaps += sum(a[side][k] for a in audits["final"] for side in ("before", "after")
                    for k in ("activity", "journey", "other_calls"))  # calls vs activities, journeys, calls
    out["E3-011"] = overlaps
    links = [link_counts(f) for f in folders]
    out["E3-012"] = sum(x["kept"] for x in links)
    out["E3-013"] = sum(x["changed"] for x in links)
    out["E3-210"] = sum(x["senders"] for x in links)
    out["E3-014"] = sum(x["visits"] for x in links)
    out["E3-015"] = sum(x["messages"] for x in links)
    check = {st: Counter() for st in audits}
    for st, items in audits.items():
        for a in items:
            check[st].update({k: a["checks"].get(k, 0) for k in
                              ("scheduled_overlap", "meeting_period", "meeting_invitation", "in_person_visit")})
    out["E3-077"], out["E3-078"] = check["before"]["scheduled_overlap"], check["final"]["scheduled_overlap"]
    out["E3-079"], out["E3-080"] = check["before"]["meeting_period"], check["before"]["meeting_invitation"]
    out["E3-081"], out["E3-082"] = check["before"]["in_person_visit"], check["final"]["in_person_visit"]
    failures = sum(len(a["failures"]) for a in audits["before"] + audits["final"])
    failures += sum(int(g["violations"]) for g in graphs) + overlaps
    out["E3-198"] = f"{failures} failures"
    sender = sum(len(a["sender_issues_before"]) + len(a["sender_issues_after"]) for a in audits["final"])
    out["E3-199"] = f"{sender} sender issues"

    # --- messages (first review; judge: Claude Opus 5.6)
    mrows = {m: [x for x in messages if x["mode"] == m] for m in MODES}
    for i, m in enumerate(MODES):  # table rows E3-016..021
        r, o, n = split3([x["preferred"] for x in mrows[m]])
        out[f"E3-0{16 + 3 * i}"], out[f"E3-0{17 + 3 * i}"], out[f"E3-0{18 + 3 * i}"] = r, o, n
    out["E3-062"] = len(messages)
    out["E3-063"], out["E3-064"] = len(mrows["Rule"]), len(mrows["LLM"])
    out["E3-065"] = sum(x["preferred"] == "equal" for x in messages)
    out["E3-066"] = sum(x["preferred"] == "disagreement" for x in messages)
    repairs = {m: sum(x["before_score"] == "conflict" and x["after_score"] == "consistent" for x in mrows[m])
               for m in MODES}
    assert repairs == {m: sum(int(h["message_repairs"]) for h in hist if h["mode"] == m) for m in MODES}
    out["E3-067"], out["E3-068"] = repairs["Rule"], repairs["LLM"]
    new = sum(x["before_score"] != "conflict" and x["after_score"] == "conflict" for x in messages)
    out["E3-069"] = "no" if new == 0 else new
    drafts = [v for f in folders for v in jread(f / "drafts.json").values()]
    inv, fol = sum(bool(v.get("invitation")) for v in drafts), sum(bool(v.get("followup")) for v in drafts)
    out["E3-070"], out["E3-071"], out["E3-072"] = inv, fol, inv + fol
    out["E3-073"] = sum(x["kind"] == "invitation" for x in messages)
    out["E3-074"] = sum(x["kind"] == "followup" for x in messages)
    out["E3-075"] = sum(x["before_score"] == "conflict" and x["after_score"] == "consistent" for x in messages)
    out["E3-076"] = sum(x["before_score"] == "conflict" and x["after_score"] == "conflict" for x in messages)
    out["E3-206"] = f"{out['E3-074']} follow-ups + {out['E3-073']} invitation"
    out["E3-207"] = sum(x["before_score"] == "conflict" and x["after_score"] == "conflict" for x in mrows["LLM"])

    # --- meeting arrangements and new correspondence (first review; judge: GPT-6.3 Astra)
    meet = {m: [x for x in calendar if x["kind"] == "meeting" and x["mode"] == m] for m in MODES}
    corr = {m: [x for x in calendar if x["kind"] == "correspondence" and x["mode"] == m] for m in MODES}
    applied = {(a["action"], a["mode"]): [] for a in comp}
    for a in comp:
        applied[a["action"], a["mode"]].append(a)
    sections = [  # (first claim id, judgments per mode) in the order of the paper's table
        ("E3-022", {m: [x["preference"] for x in meet[m]] for m in MODES}),
        ("E3-028", {m: [x["preference"] for x in corr[m]] for m in MODES}),
        ("E3-034", {m: [x["revised_judgment"] for x in applied.get(("routine", m), [])] for m in MODES}),
        ("E3-040", {m: [x["revised_judgment"] for x in applied.get(("companion", m), [])] for m in MODES}),
        ("E3-046", {m: [x["revised_judgment"] for x in applied.get(("retailer", m), [])] for m in MODES}),
        ("E3-052", {m: [x["revised_judgment"] for x in applied.get(("activity", m), [])] for m in MODES}),
        ("E3-058", {m: [x["revised_judgment"] for x in applied.get(("shift", m), [])] for m in MODES}),
    ]
    for first, per_mode in sections:
        base = int(first[3:])
        for i, m in enumerate(MODES):
            if not per_mode[m]:  # no revision of this type was applied: the table prints one dash
                out[f"E3-{base + 3 * i:03d}"] = "---"
                continue
            for j, v in enumerate(split3(per_mode[m])):
                out[f"E3-{base + 3 * i + j:03d}"] = v

    # --- meeting arrangements in detail
    allmeet = meet["Rule"] + meet["LLM"]
    ctx = [json.loads(x["context"]) for x in allmeet]
    out["E3-083"] = len(allmeet)
    out["E3-084"] = sum(c["before"][0] != c["after"][0] for c in ctx)
    out["E3-085"] = sum(c["before"][2:] != c["after"][2:] for c in ctx)
    out["E3-086"] = sum(x["preference"] == "after" for x in meet["Rule"])
    out["E3-087"] = len(meet["LLM"])
    out["E3-088"] = sum(x["preference"] == "disagreement" for x in allmeet)
    out["E3-089"] = sum(x["preference"] == "uncertain" for x in allmeet)
    # LLM-assisted meeting revisions that replaced a contact with another in the same role and kept the time
    ctx_llm = [(json.loads(x["context"]), x["preference"]) for x in meet["LLM"]]
    same_role = [(c, p) for c, p in ctx_llm
                 if c["before"][0] != c["after"][0] and c["before"][1] == c["after"][1] and c["before"][2:] == c["after"][2:]]
    out["E3-208"] = f"{len(same_role)} of {len(ctx_llm)}"
    out["E3-209"] = sum(p != "after" and p != "before" for _, p in same_role)  # ties, disagreements, insufficient evidence
    allcorr = corr["Rule"] + corr["LLM"]
    out["E3-090"] = len(allcorr)
    out["E3-091"] = sum(x["preference"] == "after" for x in allcorr)
    fav = sum(x["preference"] == "after" for x in corr["Rule"])
    out["E3-092"] = f"both ({fav})" if fav == len(corr["Rule"]) else f"{fav} of {len(corr['Rule'])}"
    out["E3-093"] = len(corr["LLM"])
    out["E3-094"] = sum(x["preference"] == "after" for x in corr["LLM"])

    # --- broader review (everyday activities and purchases)
    out["E3-095"] = len(edits)
    out["E3-096"] = sum(x["applied"] == "True" for x in edits)
    rejected = Counter(x["action"] for x in edits if x["applied"] != "True")
    out["E3-097"], out["E3-098"] = rejected["shift"], rejected["date"]
    out["E3-099"], out["E3-100"] = rejected["companion"], rejected["activity"]
    final = Counter(x["revised_judgment"] for x in comp)
    first_pass = Counter(x["original_judgment"] for x in comp)
    out["E3-101"], out["E3-102"] = final["after"], final["before"]
    out["E3-103"] = len(comp) - final["after"] - final["before"]
    out["E3-104"], out["E3-105"] = final["uncertain"], final["equal"]
    n = final["disagreement"]
    out["E3-106"] = "once" if n == 1 else f"{n} times"
    out["E3-107"] = sum(x["preference"] == "equal" for x in controls)
    out["E3-108"], out["E3-109"] = first_pass["after"], first_pass["before"]

    # --- retailer sensitivity
    ret = [x for x in comp if x["action"] == "retailer"]
    out["E3-110"] = len(ret)
    restricted = Counter(x["restricted_judgment"] for x in ret)
    out["E3-111"], out["E3-112"] = restricted["after"], restricted["uncertain"]
    full = Counter(x["revised_judgment"] for x in ret)
    out["E3-113"], out["E3-114"], out["E3-115"] = full["after"], full["before"], len(ret) - full["after"] - full["before"]

    def sellers(text):
        return {o[0] for o in json.loads(text)["purchase_history"]["other_online_orders"]}

    hidden = only_one = fav_orig = fav_rev = 0
    for x in ret:
        all_s = sellers(x["context"])
        kept = sellers(x["restricted_context"]) if x["restricted_context"] else all_s
        hidden += x["original"] in (all_s - kept)
        used_orig, used_rev = x["original"] in all_s, x["revision"] in all_s
        if used_orig != used_rev:
            only_one += 1
            fav_orig += used_orig and x["revised_judgment"] == "before"
            fav_rev += used_rev and x["revised_judgment"] == "after"
    out["E3-116"] = hidden
    out["E3-117"] = only_one
    out["E3-118"] = f"{fav_orig}/{fav_rev}" if fav_orig + fav_rev == only_one else f"{fav_orig}/{fav_rev} of {only_one}"
    swim = [x for x in edits if x["action"] == "companion" and x["applied"] == "True" and x["events"]
            and "pediatrician" in x["before"] and "gym" in x["after"]]
    assert len(swim) == 1, "expected one companion change from the paediatrician to a gym partner"
    out["E3-119"] = int(swim[0]["events"])

    # --- revisions by person and planning method (supplementary table)
    assert [h["person"] for h in hist[::2]] == people
    byk = {(h["person"], h["mode"]): h for h in hist}
    cid = 120
    for person in people:
        for m in MODES:
            h = byk[person, m]
            for key in ("message_edits", "meeting_decisions", "new_correspondence", "broader_applied",
                        "preferred_after", "preferred_before"):
                out[f"E3-{cid}"] = int(h[key])
                cid += 1
    assert cid == 192 and len(PEOPLE) == len(people)

    # --- summary figures
    rule_meet = len(meet["Rule"])
    out["E3-192"] = f"{out['E3-086']}/{rule_meet}"
    share = lambda m: 100 * sum(x["preferred"] == "after" for x in mrows[m]) / len(mrows[m])
    n_after = {m: sum(x["preferred"] == "after" for x in mrows[m]) for m in MODES}
    out["E3-193"] = (f"{n_after['LLM']}/{len(mrows['LLM'])} > {n_after['Rule']}/{len(mrows['Rule'])}"
                     if share("LLM") > share("Rule") else "not larger")
    routine = [a for m in MODES for a in applied.get(("routine", m), [])]
    comp_ = [a for m in MODES for a in applied.get(("companion", m), [])]
    out["E3-194"] = f"{sum(a['revised_judgment'] == 'after' for a in routine)}/{len(routine)}"
    out["E3-195"] = f"{sum(a['revised_judgment'] == 'after' for a in comp_)}/{len(comp_)}"
    out["E3-196"] = f"{out['E3-065']}/{len(messages)}"
    out["E3-197"] = f"{full['before']}/{len(ret)}"
    out["E3-200"] = sum(int(h["broader_rejected"]) for h in hist)
    out["E3-201"] = f"{len({x['model'] for x in cost})} models"
    # order disagreements stay in their own category: every 'disagreement' has two different votes,
    # every winner has two identical votes
    split = tied = True
    for x in calendar:
        votes = {v["preferred"] for v in json.loads(x["votes"])}
        split &= (len(votes) > 1) == (x["preference"] == "disagreement")
    for x in comp:
        votes = {v["preferred"] for v in json.loads(x["new_votes"])}
        tied &= (len(votes) > 1) == (x["revised_judgment"] == "disagreement")
    out["E3-202"] = "disagreement kept separate" if (split and tied) else "order disagreements merged"
    groups = [g for f in folders for g in jread(f / "calendar-applied.json") if g["applied"]]
    out["E3-203"] = f"{len(groups)} decisions / {sum(len(g['events']) for g in groups)} meetings"
    assert len(groups) == out["E3-083"], "calendar decisions differ from the reviewed meeting arrangements"
    pairs = Counter((t["person"], t["mode"]) for t in trans)
    out["E3-204"] = sum(1 for c in pairs.values() if c == 2)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replay", required=True)
    ap.add_argument("--assess", required=True)
    ap.add_argument("--coordinated", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    values = collect(a.replay, a.assess, a.coordinated)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({k: {"value": v} for k, v in sorted(values.items())}, indent=1) + "\n")
    print(f"wrote {len(values)} observed values to {a.out}")


if __name__ == "__main__":
    main()
