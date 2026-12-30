"""Tabulation of the frozen confirmation outcomes, always retaining all histories."""

import argparse
import csv
import random
import re
import statistics as st
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from confirmation import COHORT, verify
from evidence_audit import ARMS, index
from journal import measure
from journal.common import read, save, table
from matched_report import compare
from message_audit import get_weekday
from platform_audit import platforms


def rows(path):
    with path.open(newline="") as src:
        return list(csv.DictReader(src))


def direction(value):
    return "positive" if value > 0 else "negative" if value < 0 else "even"


def classification(msg, x):
    day = get_weekday(msg)
    expected = datetime.fromisoformat(x["start"]).strftime("%a").lower()
    target = platforms(x["planned_topic"])
    actual = platforms(msg)
    return dict(
        weekday=("missing" if not day else "correct" if day == expected else "wrong"),
        platform=(
            "unscored"
            if x["place"] != "online" or len(target) != 1
            else "missing"
            if not actual
            else "correct"
            if actual == target
            else "wrong"
        ),
        online_for_physical=int(
            x["place"] != "online" and bool(re.search(r"\bonline\b", msg, re.I))
        ),
    )


def contrast(data, b, a, outcome):
    by_person = defaultdict(list)
    by_hist = {(r["history"], r["arm"]): r for r in data}
    for r in data:
        if r["arm"] != b:
            continue
        s = by_hist[r["history"], a]
        assert s["messages"] == r["messages"]
        if not s["messages"]:
            continue
        by_person[r["profile"]].append(100 * (s[outcome] - r[outcome]) / r["messages"])
    cluster = [st.mean(v) for v in by_person.values() if len(v) == 2]
    rng = random.Random(310726)
    boot = sorted(st.mean(rng.choices(cluster, k=len(cluster))) for _ in range(10000))
    return dict(
        contrast=a + " minus " + b,
        outcome=outcome,
        personas=len(cluster),
        per_100=round(st.mean(cluster), 4),
        lower=round(boot[249], 4),
        upper=round(boot[9749], 4),
    )


def aggregate(data):
    result = {k: sum(r[k] for r in data) for k, v in data[0].items() if type(v) == int}
    for k in ("preference", "factual"):
        for v in ("positive", "negative", "even"):
            result[k + "_" + v] = sum(r[k + "_direction"] == v for r in data)
    result["histories"] = len(data)
    result["edited_histories"] = sum(r["edits"] > 0 for r in data)
    return result


def coverage(h):
    x = read(h / "initial" / "scores.json")
    y = read(h / "structural" / "scores.json")
    initial = index(h / "initial")
    meetings = {r["id"]: r for r in initial.values() if r["kind"] == "meeting"}
    named = {k for k, m in meetings.items() if m.get("contact")}
    notices = [r for r in initial.values() if r["kind"] == "message"]
    links = {r["about"] for r in notices} & named
    r = x["rules"]
    diff = compare(x, y)
    stats = dict(
        history=h.name,
        planner=h.name[-4],
        records=len(initial),
        triples=x["triples"],
        meetings=len(meetings),
        named=len(named),
        linked=len(links),
        messages=len(notices),
        earlier_month=sum(
            v["start"][:7] < meetings[v["about"]]["start"][:7] for v in notices
        ),
        shacl_violations=len(x["shacl"]),
        shacl_pass=int(not x["shacl"]),
        fixed_meeting=int(x["evidence"]["meeting_ok"]),
        fixed_trip=int(x["evidence"]["trip_ok"]),
        formal_repairs=len(diff["repaired"]),
        formal_new=len(diff["new"]),
        formal_lost=len(diff["lost"]),
    )
    for rule in (
        "visit_link",
        "overlap",
        "weekly_slot",
        "travel",
        "invitation",
        "participant",
    ):
        for cat in ("pass", "flag", "missing"):
            stats[rule + "_" + cat] = r[rule].get(cat, 0)
    counts = Counter()
    for f in sorted((h / "coverage-log").glob("*.json")):
        d = read(f)
        kind = d["kind"]
        n = len(d["targets"])
        counts[kind + "_months"] += 1
        counts[kind + "_requested"] += n
        counts[kind + "_over22"] += max(0, n - 22)
        counts[kind + "_months_over22"] += int(n > 22)
        covered = set()
        for b in d["attempts"]:
            assert not covered.intersection(b["requested"])
            assert set(b["covered"]) <= set(b["requested"])
            covered.update(b["covered"])
            if b["attempt"] == 0:
                counts[kind + "_batches"] += 1
                counts[kind + "_first"] += len(b["covered"])
                counts[kind + "_empty"] += int(b["returned"] == 0)
            else:
                counts[kind + "_retries"] += 1
                counts[kind + "_recovered"] += len(b["covered"])
        assert set(d["unresolved"]) == set(d["targets"]) - covered
        counts[kind + "_missing"] += len(d["unresolved"])
    for kind in ("message", "visit"):
        for k in (
            "months",
            "requested",
            "over22",
            "months_over22",
            "batches",
            "first",
            "empty",
            "retries",
            "recovered",
            "missing",
        ):
            key = kind + "_" + k
            stats[key] = counts[key] if h.name.endswith("_P_01") else ""
    return stats


def report(base, out):
    verify(base)
    out.mkdir(exist_ok=True, parents=True)
    src = base / COHORT
    audit = base / "audit"
    labels = read(audit / "labels.json")
    versions = read(audit / "singles.json")
    verdicts = rows(audit / "verdicts.csv")
    v = {(r["history"], r["condition"], r["id"]): r for r in verdicts}
    refs = defaultdict(list)
    for r in rows(audit / "index.csv"):
        refs[r["history"], r["condition"]].append(r)
    summaries = []
    changes = []
    vetoes = []
    planners = []
    for h in sorted(src.glob("*_01")):
        planners.append(coverage(h))
        before = index(h / "structural")
        topics = {
            r["id"]: r["text"]
            for r in read(h / "schedule.json")
            if r["kind"] == "meeting"
        }
        base_score = read(h / "structural/scores.json")
        for a in ARMS:
            dest = h if a == "standard" else base / "ablation" / COHORT / a / h.name
            after = index(dest / "revised")
            assert set(after) == set(before)
            diff = compare(base_score, read(dest / "revised/scores.json"))
            delta = measure.delta(base_score, read(dest / "revised/scores.json"))
            guard = read(dest / ("guard-log.json" if a == "standard" else "guard.json"))
            for entry in guard:
                if entry["published"]:
                    continue
                event = before[before[entry["id"]]["about"]]
                vetoes.append(
                    dict(
                        history=h.name,
                        arm=a,
                        id=entry["id"],
                        start=event["start"],
                        place=event["place"],
                        title=event["text"],
                        planned_topic=topics[event["id"]],
                        before=entry["original"],
                        blocked=entry["candidate"],
                        reasons=", ".join(entry["reasons"]),
                    )
                )
            c = Counter()
            for item in refs[h.name, a]:
                k = item["id"]
                old = versions[item["pre"]][1]
                new = versions[item["post"]][1]
                assert (
                    old["message"] == before[k]["text"]
                    and new["message"] == after[k]["text"]
                )
                assert before[k]["kind"] == "message" and after[k] == dict(
                    before[k], text=after[k]["text"]
                )
                c["messages"] += 1
                for phase, x in [("pre", old), ("post", new)]:
                    result = classification(x["message"], x)
                    for key in ("weekday", "platform"):
                        c[phase + "_" + key + "_" + result[key]] += 1
                    c[phase + "_online_for_physical"] += result["online_for_physical"]
                    c[phase + "_screen_" + labels[item[phase]]] += 1
                oldlabel = labels[item["pre"]]
                newlabel = labels[item["post"]]
                c["screen_repaired"] += int((oldlabel, newlabel) == ("yes", "no"))
                c["screen_introduced"] += int((oldlabel, newlabel) == ("no", "yes"))
                if not item["comparison"]:
                    continue
                pair = v[h.name, a, k]
                c["edits"] += 1
                c["preferred_" + pair["preferred"]] += 1
                status = (pair["before"], pair["after"])
                fact = (
                    "repair"
                    if status == ("yes", "no")
                    else "new"
                    if status == ("no", "yes")
                    else "stable"
                    if set(status) <= {"yes", "no"}
                    else "ambiguous"
                )
                c[fact] += 1
                changes.append(
                    dict(
                        history=h.name,
                        arm=a,
                        id=k,
                        planned_topic=old["planned_topic"],
                        title=old["title"],
                        place=old["place"],
                        date=old["start"],
                        weekday=old["weekday"],
                        counterpart=old["counterpart"],
                        before=old["message"],
                        after=new["message"],
                        preferred=pair["preferred"],
                        factual_change=fact,
                        pair_before=pair["before"],
                        pair_after=pair["after"],
                        screen_before=oldlabel,
                        screen_after=newlabel,
                        reason1=pair["reason1"],
                        reason2=pair["reason2"],
                    )
                )
            assert c["edits"] == sum(before[k] != after[k] for k in before)
            assert c["messages"] == sum(x["kind"] == "message" for x in before.values())
            assert c["edits"] == sum(bool(x["published"]) for x in guard)
            net = c["preferred_after"] - c["preferred_before"]
            facts = c["repair"] - c["new"]
            row = dict(
                history=h.name,
                profile=h.name[:-5],
                planner=h.name[-4],
                arm=a,
                messages=c["messages"],
                pre_guard=len(guard),
                vetoed=len(guard) - c["edits"],
                veto_weekday=sum(
                    any("weekday" in s for s in x["reasons"]) for x in guard
                ),
                veto_platform=sum(
                    any("platform" in s for s in x["reasons"]) for x in guard
                ),
                edits=c["edits"],
                repairs=c["repair"],
                introduced=c["new"],
                ambiguous=c["ambiguous"],
                factual_net=facts,
                factual_direction=direction(facts),
                prefer_revision=c["preferred_after"],
                prefer_original=c["preferred_before"],
                equal=c["preferred_equal"],
                uncertain=c["preferred_uncertain"] + c["preferred_disagree"],
                preference_net=net,
                preference_direction=direction(net),
                rules_repaired=len(diff["repaired"]),
                rules_introduced=len(diff["new"]),
                rules_lost=len(diff["lost"]),
                rules_gained=len(diff["gained"]),
                evidence_lost=sum(len(x) for x in delta["lost_evidence"].values()),
                references_ok=int(
                    all(
                        read(dest / "revised/scores.json")["evidence"][k]
                        for k in ["meeting_ok", "trip_ok"]
                    )
                ),
            )
            for phase in ("pre", "post"):
                for key in (
                    "screen_yes",
                    "screen_uncertain",
                    "weekday_wrong",
                    "weekday_correct",
                    "platform_correct",
                    "platform_wrong",
                    "platform_missing",
                    "online_for_physical",
                ):
                    row[phase + "_" + key] = c[phase + "_" + key]
            row.update(
                screen_repaired=c["screen_repaired"],
                screen_introduced=c["screen_introduced"],
            )
            summaries.append(row)
    assert len(planners) == 24 and len(summaries) == 96
    groups = []
    omit = []
    for a in ARMS:
        sel = [r for r in summaries if r["arm"] == a]
        for planner in ("all", "S", "P"):
            grp = [r for r in sel if planner == "all" or r["planner"] == planner]
            groups.append(dict(arm=a, planner=planner, **aggregate(grp)))
        for r in sel:
            omit.append(
                dict(arm=a, omit=r["history"], **aggregate([x for x in sel if x != r]))
            )
    for title, data in [
        ("history", summaries),
        ("standard", [r for r in summaries if r["arm"] == "standard"]),
        ("planners", planners),
        ("groups", groups),
        ("leave-one-out", omit),
        ("controls", [x for x in verdicts if x["condition"] == "control"]),
        ("changes", changes),
        ("vetoes", vetoes),
        (
            "contrasts",
            [
                contrast(summaries, b, a, k)
                for b, a in (("A", "B"), ("B", "C"))
                for k in ("factual_net", "preference_net")
            ],
        ),
    ]:
        if data:
            table(out / (title + ".csv"), data)
        else:
            save(out / (title + ".json"), [])
    for g in groups:
        if g["planner"] == "all":
            print(
                *(
                    g[k]
                    for k in "arm messages pre_guard vetoed edits repairs introduced ambiguous prefer_revision prefer_original equal uncertain factual_positive factual_negative preference_positive preference_negative edited_histories pre_screen_yes post_screen_yes".split()
                )
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    report(a.base, a.out)
