#!/usr/bin/env python3
"""Collect the observed values for E2 (daily-life changes) from FRESH outputs.

Inputs written by daily_life_changes.sh:
  --replay   offline replay of PKG-6x4 (frozen code, stored GPT-5.4 mini responses):
             <replay>/long0N/{Rule,LLM}/long0N/{audit.json,design.json,*.nq} and
             <replay>/results/transitions.csv (rebuilt by `paired_long.pipeline.report`)
  --config   longitudinal.yaml frozen with the study (scenario inputs)
  --life     output of experiments/make/life_changes.py (totals.json, comparisons.csv)
Output: {claim_id: observed_value}.
"""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import yaml

PEOPLE = ["Researcher", "Healthcare worker", "Parent", "Student", "Frequent traveller", "Expatriate"]
CHANGE = {"job_change": "New on-site job", "move": "Move", "retire": "Retirement", "start_job": "Starts hybrid job",
          "new_remote": "New remote job"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
STAND = re.compile(rb"Daily Standup", re.I)


def month_span(a, b):
    a, b = date.fromisoformat(a), date.fromisoformat(b)
    return (b.year - a.year) * 12 + b.month - a.month


def transitions(path):
    return list(csv.DictReader(Path(path).open(encoding="utf-8-sig")))



def collect(replay, config, life):
    replay, out = Path(replay), {}
    cfg = yaml.safe_load(Path(config).read_text())
    profiles = cfg["profiles"]
    rows = transitions(replay / "results/transitions.csv")
    by = {(r["person"], r["mode"], r["change"]): r for r in rows}
    n = lambda r, k: int(r[k])

    # --- longitudinal table: per person, first/second change, in the paper order
    cid = 1
    plan = []  # (person index, change index, label)
    order = {"job_change": "New on-site job", "start_job": "Starts hybrid job", "move": "Move", "retire": "Retirement"}
    for i, p in enumerate(profiles):
        for c in p["changes"]:
            if p["profile"] == "expat" and c["kind"] == "job_change":
                label = "New remote job"
            else:
                label = order[c["kind"]]
            plan.append((i, c, label))
    # the paper lists rows by person and chronologically, except that the expatriate's two
    # changes appear (Move, New remote job) as in the config
    for i, c, _label in plan:
        pid = f"long{i + 1:02}"
        kind = c["kind"]
        r_rule = by.get((pid, "Rule", kind))
        r_llm = by.get((pid, "LLM", kind))
        out[f"E2-{cid:03}"] = month_span(r_rule["period_start"], r_rule["end_exclusive"])
        out[f"E2-{cid + 1:03}"] = f"{n(r_rule, 'commute_days_without')}→{n(r_rule, 'commute_days_with')}"
        out[f"E2-{cid + 2:03}"] = f"{n(r_llm, 'commute_days_without')}→{n(r_llm, 'commute_days_with')}"
        out[f"E2-{cid + 3:03}"] = f"{n(r_rule, 'work_in_person_without')}→{n(r_rule, 'work_in_person_with')}"
        out[f"E2-{cid + 4:03}"] = f"{n(r_llm, 'work_in_person_without')}→{n(r_llm, 'work_in_person_with')}"
        cid += 5
    assert cid == 61, cid

    parent = by[("long03", "Rule", "move")], by[("long03", "LLM", "move")]
    out["E2-061"] = n(parent[0], "commute_days_with") - n(parent[0], "commute_days_without")
    out["E2-062"] = n(parent[1], "commute_days_with") - n(parent[1], "commute_days_without")
    pm = [c for c in profiles[2]["changes"] if c["kind"] == "move"][0]
    out["E2-063"] = f"{profiles[2]['commute_minutes']}→{pm['minutes']}"

    # --- E2-064: comparisons whose earlier records are unchanged (checked on the audit files)
    kept = 0
    for d in sorted(replay.glob("long0*")):
        for mode in ("Rule", "LLM"):
            audit = json.loads((d / mode / d.name / "audit.json").read_text())
            for variant, a in audit.items():
                if variant == "unchanged":
                    continue
                e = a["earlier_comparison"]
                if not any(e[k] for k in ("modified", "added", "lost")) and e["earlier"] > 0 and not any(
                        v["added"] or v["removed"] for v in a["unaffected_finances"].values()):
                    kept += 1
    out["E2-064"] = kept

    # --- configuration facts
    out["E2-065"] = len(profiles)
    kinds = [[c["kind"] for c in p["changes"]] for p in profiles]
    # every scenario has a move and an employment transition (job change, new job or retirement)
    assert all("move" in k and {"job_change", "start_job", "retire"} & set(k) for k in kinds)
    out["E2-066"] = sum("job_change" in k for k in kinds)  # the scenarios that change employer
    out["E2-067"] = sum("start_job" in k for k in kinds)
    out["E2-068"] = sum("retire" in k for k in kinds)
    out["E2-069"] = f"{cfg['observation']['start'].year}-{cfg['observation']['end'].year}"
    files = Counter()
    for d in sorted(replay.glob("long0*")):
        for mode in ("Rule", "LLM"):
            for v in ("unchanged", "first_only", "history"):
                files[(d.name, mode)] += (d / mode / d.name / f"{v}.nq").exists()
    out["E2-070"] = min(files.values()) if len(files) == 12 else 0
    out["E2-071"] = sum(c["kind"] == "job_change" and c.get("mode") == "onsite" for p in profiles for c in p["changes"])

    # --- E2-072: LLM recurring work meetings are all virtual (long04, after the job starts)
    out["E2-072"] = recurring_virtual_types(replay / "long04/LLM/long04/before.nq", profiles[3]["changes"][0]["date"],
                                            profiles[3]["changes"][1]["date"])
    # --- E2-106: weekly group/team meetings without either transition (long01 researcher, long06 expatriate)
    weekly = {m: {p: weekly_modes(replay / p / m / p / "unchanged.nq") for p in ("long01", "long06")} for m in ("Rule", "LLM")}
    rules_online = all(v == {"virtual"} for v in weekly["Rule"].values())
    llm_in_person = all(v == {"in_person"} for v in weekly["LLM"].values())
    out["E2-106"] = "online vs in person" if rules_online and llm_in_person else f"{weekly}"
    first = [p["changes"][0]["date"] for p in profiles]
    second = [p["changes"][1]["date"] for p in profiles]
    for i in range(6):
        out[f"E2-{73 + 2 * i:03}"] = f"{MONTHS[first[i].month - 1]} {first[i].year}"
        out[f"E2-{74 + 2 * i:03}"] = f"{MONTHS[second[i].month - 1]} {second[i].year}"
    for i, p in enumerate(profiles):
        mv = [c for c in p["changes"] if c["kind"] == "move"][0]
        out[f"E2-{85 + i:03}"] = f"{p['commute_minutes']}→{mv['minutes']}"
    out["E2-091"] = sum((d / m / d.name / f"{v}.nq").exists() for d in sorted(replay.glob("long0*"))
                        for m in ("Rule", "LLM") for v in ("unchanged", "first_only", "history"))
    cnt = Counter((r["person"], r["mode"]) for r in rows)
    out["E2-092"] = min(cnt.values()) if len(cnt) == 12 and len(set(cnt.values())) == 1 else 0
    out["E2-093"] = standups_in_person(replay / "long04/Rule/long04/before.nq", profiles[3]["changes"][0]["date"],
                                       profiles[3]["changes"][1]["date"])

    # --- E2-094..099: four-year scenarios (repository generator, rule-based)
    totals = json.loads((Path(life) / "totals.json").read_text())
    comps = list(csv.DictReader((Path(life) / "comparisons.csv").open()))
    cases = {r["case"] for r in comps}
    out["E2-094"] = len(cases)
    shifted = [r for r in comps if r["variant"] != "baseline"]
    out["E2-095"] = len(shifted)
    shifts = {(date.fromisoformat(r[r["variant"]]) - date.fromisoformat(next(
        b[r["variant"]] for b in comps if b["case"] == r["case"] and b["variant"] == "baseline"))).days for r in shifted}
    out["E2-096"] = shifts.pop() if len(shifts) == 1 else 0
    ok = all(t["correct_changes"] == t["required_changes"] for k, t in totals.items() if k != "baseline")
    out["E2-097"] = sum(totals[k]["correct_changes"] for k in ("job", "move", "retirement")) if ok else 0
    clean = all(t["unintended"] == 0 and t["earlier_changed"] == 0 for t in totals.values())
    out["E2-098"] = sum(totals[k]["unaffected"] for k in ("job", "move", "retirement")) if clean else 0
    # E2-099: the scenarios cross a year boundary and contain 29 February; report the day of month of the
    # leap-day transition date found in the generated scenario designs.
    dates = {r[k] for r in comps for k in ("job", "move", "retirement")}
    leap = sorted({date.fromisoformat(d) for d in dates if d.endswith("-02-29")})
    boundary = any(d.endswith("-12-31") or d.endswith("-01-01") for d in dates)
    out["E2-099"] = leap[0].day if leap and boundary else 0

    # --- E2-100..105: finances, remote work, countries, horizon
    moves = [r for r in rows if r["change"] == "move"]
    out["E2-100"] = "all %d moves" % len(moves) if all(r["salary_without"] == r["salary_with"] for r in moves) else "changed"
    jobs = [r for r in rows if r["change"] == "job_change"]
    out["E2-101"] = "all job changes/new jobs" if all(
        r["rent_without"] == r["rent_with"] for r in jobs) else "changed"
    # after the remote job (long06, second change) and after retirement (long02)
    ends = [r for r in rows if (r["person"], r["change"], r["period_start"]) == ("long06", "job_change", "2025-11-01")
            or r["change"] == "retire"]
    assert len(ends) == 4, ends
    out["E2-102"] = sum(int(r["work_in_person_with"]) for r in ends)
    pr, pl = by[("long03", "Rule", "move")], by[("long03", "LLM", "move")]
    out["E2-103"] = "no increase" if all(int(r["work_in_person_with"]) <= int(r["work_in_person_without"])
                                         for r in (pr, pl)) else "increase"
    out["E2-104"] = len({p["locale"] for p in profiles})
    finance = [r for r in rows if r["salary_without"] != "" and r["rent_without"] != ""]  # windows with salary and rent counts
    last = date.fromisoformat(max(r["end_exclusive"] for r in finance))  # exclusive end: the month before is the last one
    y, m = (last.year - 1, 12) if last.month == 1 else (last.year, last.month - 1)
    out["E2-105"] = f"{MONTHS[m - 1][:3]} {y}"
    return out


EVENT = re.compile(rb'^(<[^>]*>) <https://(?:schema\.org/(name|startDate)|w3id\.org/synthpkg/(meetingMode|isRecurring|eventCategory))> "([^"]*)"')


def work_events(nq, start, end):
    """Observed work events of a graph with start date in [start, end): list of attribute dicts."""
    ev = defaultdict(dict)
    for line in Path(nq).read_bytes().splitlines():
        m = EVENT.match(line)
        if m:
            ev[m[1]][(m[2] or m[3]).decode()] = m[4].decode()
    lo, hi = str(start), str(end)
    return [e for e in ev.values() if e.get("eventCategory") == "work" and "meetingMode" in e
            and lo <= e["startDate"][:10] < hi]


def standups_in_person(nq, start, end):
    """In-person 'Daily Standup' meetings (exact title) starting in [start, end)."""
    return sum(e["name"] == "Daily Standup" and e["meetingMode"] == "in_person" for e in work_events(nq, start, end))


def weekly_modes(nq):
    """Meeting modes of the recurring work meetings whose title starts with 'Weekly'."""
    return {e["meetingMode"] for e in work_events(nq, "0000-01-01", "9999-12-31")
            if e["isRecurring"] == "true" and e["name"].startswith("Weekly")}


def recurring_virtual_types(nq, start, end):
    """Number of recurring work-meeting types (by title) in the window that are all virtual; 0 if any is in person."""
    modes = defaultdict(set)
    for e in work_events(nq, start, end):
        if e["isRecurring"] == "true":
            modes[e["name"]].add(e["meetingMode"])
    return len(modes) if modes and all(m == {"virtual"} for m in modes.values()) else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--life", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    res = collect(a.replay, a.config, a.life)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
