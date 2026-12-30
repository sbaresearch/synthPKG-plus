"""Assemble history-level results from stored responses and RDF audits, without model calls."""

import argparse
import collections
import csv
import json
import re
import statistics
from pathlib import Path

from paired_long.expanded.prepare import OLD, ROOT, sha


def read(p):
    return json.loads(p.read_text())


def csvout(dest, name, rows):
    with (dest / (name + ".csv")).open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def summarize(dest):
    dest.mkdir(parents=True, exist_ok=True)
    records = []
    history = []
    decisions = []
    manifest = []
    costs = []
    edits = []
    delayed = []
    ct = collections.Counter()
    words = collections.defaultdict(list)
    for i in range(1, 7):
        name = "long%02d" % i
        d = ROOT / name
        meta = read(d / "baseline.json")
        template = meta["profile"]["profile"]
        env = read(d / "environment.json")
        assert env == read(OLD / name / "environment.json")
        ct["cached"] += meta["cached_calls"]
        ct["plan_cost"] += meta["plan_cost_if_uncached"]
        stages = {}
        for p in (d / "calls").glob("*/*/requests.jsonl"):
            for line in p.read_text().splitlines():
                rr = json.loads(line)
                stages[rr["key"]] = rr["step"]
        for fee in read(d / "provider/spending.json"):
            if fee["pending"]:
                ct["reservations_only"] += 1
                continue
            res = read(d / "provider/responses" / (fee["key"] + ".json"))
            assert res["key"] == fee["key"] and res["usage"] == fee["usage"]
            costs.append(
                dict(
                    person=name,
                    model=res["resolved_model"],
                    stage=stages[fee["key"]],
                    request_id=fee["key"],
                    usd=fee["usd"],
                    input_tokens=fee["usage"]["input_tokens"],
                    output_tokens=fee["usage"]["output_tokens"],
                )
            )
        for arm in ["Rule", "LLM"]:
            folder = d / arm / name
            old = OLD / name / arm / name
            ctx = dict(person=name, profile=template, method=arm)
            for key in ["unchanged.nq", "first_only.nq", "history.nq"]:
                assert sha(folder / key) == meta["old_graphs"][arm][key]
                ct["identical_native"] += 1
            oldmail = read(old / "message-review.json")
            oldchanges = read(old / "calendar-applied.json")
            for file in ("before.nq", "after.nq"):
                assert sha(old / file) == meta["old_graphs"][arm][file]
            ct["archived_message_edits"] += sum(
                x["before"] != x["after"] for x in oldmail.values()
            )
            ct["archived_participant_groups"] += sum(t["applied"] for t in oldchanges)
            ct["archived_meetings_changed"] += sum(
                len(t.get("events", [])) for t in oldchanges if t["applied"]
            )
            texts = read(folder / "text.json")
            messages = read(folder / "judged-text.json")
            facts = read(folder / "facts.json")
            acts = read(folder / "judged-activities.json")
            h = read(folder / "head-to-head.json")
            report = read(folder / "snapshot-audit.json")
            reconnected = read(folder / "continuity-applied.json")
            for phase in ("before", "after"):
                stats = report[phase]
                assert (
                    stats["shacl"]["conforms"]
                    and not stats["failures"]
                    and not stats["behavioural"]["overlaps"]
                )
                assert sha(folder / (phase + ".nq")) == stats["sha256"]
                manifest.append(
                    dict(
                        **ctx,
                        phase=phase,
                        seed=meta["profile"]["seed"],
                        persona_seed=meta["persona_seed"],
                        file=f"{name}/{arm}/{phase}.nq",
                        sha256=stats["sha256"],
                        quads=sum(stats["counts"].values()),
                        shacl=stats["shacl"]["violations"],
                        overlaps=len(stats["behavioural"]["overlaps"]),
                        invitations=stats["verified_messages"]["invitation"],
                        followups=stats["verified_messages"]["followup"],
                        continuity=stats["verified_messages"].get("reconnection", 0),
                    )
                )
            judged = {
                v["key"]: v for v in messages.values() if v["task"] == "refinement"
            }
            assert set(judged) == {
                k for k, t in texts.items() if t["before"] != t["after"]
            }
            for k, t in texts.items():
                x = facts[t["parent"]]
                for ph in ("before", "after"):
                    q = t[ph]
                    tag = t["kind"] + "_" + ph
                    words[tag].append(len(q.split()))
                    ct[tag + "_date"] += x["date"] in q
                    ct[tag + "_start_date"] += x["date"] in q and x["start"] in q
                    ct[tag + "_start_date_site"] += (
                        x["date"] in q
                        and x["start"] in q
                        and x["site"].casefold() in q.casefold()
                    )
                if t["kind"] == "followup":
                    q = oldmail[t["parent"]]["before"]
                    words["original"].append(len(q.split()))
                    ct["original_start_date"] += x["date"] in q and x["start"] in q
                    ct["original_date"] += x["date"] in q
                    if x["followup_date"] > x["date"]:
                        ct["delayed_followups"] += 1
                        row = dict(
                            **ctx, key=k, event_date=x["date"], sent=x["followup_date"]
                        )
                        for phase, text in (
                            ("archived", oldmail[t["parent"]]["after"]),
                            ("before", t["before"]),
                            ("after", t["after"]),
                        ):
                            sentence = text.split(".", 1)[0]
                            flag = bool(re.search(r"\btoday\b", sentence, re.I))
                            ct["delayed_today_" + phase] += int(flag)
                            row[phase] = sentence
                            row[phase + "_flag"] = flag
                        delayed.append(row)
                ct["status_" + t["status"]] += 1
                if t["status"] != "no concern":
                    edits.append(
                        dict(
                            **ctx,
                            key=k,
                            kind=t["kind"],
                            topic=x["topic"],
                            status=t["status"],
                            issue=t.get("critique", ""),
                            before=t["before"],
                            proposal=t.get("proposed", ""),
                            verification=t.get("verification", ""),
                            after=t["after"],
                        )
                    )
            for t in messages.values():
                ct[t["task"] + "_" + t["preferred"]] += 1
                if t["task"] == "refinement":
                    ct["facts_" + t["before_score"] + "_" + t["after_score"]] += 1
                records.append(
                    dict(
                        **ctx,
                        task=t["task"],
                        message=t["key"],
                        kind=t["kind"],
                        **t["facts"],
                        earlier=t["before"],
                        later=t["after"],
                        favoured=t["preferred"],
                        earlier_facts=t["before_score"],
                        later_facts=t["after_score"],
                        reason_order1=t["judgments"][0]["reason"],
                        reason_order2=t["judgments"][1]["reason"],
                    )
                )
            sub = collections.Counter()
            for k, z in acts.items():
                g = z["item"]
                tag = (
                    k
                    if k in ["control", "overall"]
                    else "continuity"
                    if k.startswith("r")
                    else "time"
                    if "before_hours" in g
                    else "contacts"
                )
                sub[tag] += 1
                ct[tag + "_" + z["preference"]] += 1
                if tag in ("time", "contacts"):
                    sub[tag + "_occurrences"] += sum(g["phase_counts"].values())
                decisions.append(
                    dict(
                        **ctx,
                        comparison=tag,
                        group=k,
                        preference=z["preference"],
                        context=json.dumps(g, ensure_ascii=False),
                        reason_order1=z["votes"][0]["reason"],
                        reason_order2=z["votes"][1]["reason"],
                    )
                )
            ct["direct_" + h["preference"]] += 1
            decisions.append(
                dict(
                    **ctx,
                    comparison="archived_vs_expanded",
                    group="whole",
                    preference=h["preference"],
                    context=str(h["changed"]) + " differing meeting records",
                    reason_order1=h["votes"][0]["reason"] if h["votes"] else "",
                    reason_order2=h["votes"][1]["reason"] if h["votes"] else "",
                )
            )
            assert (
                len(read(folder / "changes.json"))
                == sub["contacts_occurrences"] + sub["time_occurrences"]
            )
            assert (
                len([r for r in reconnected if r.get("applied")]) == sub["continuity"]
            )
            history.append(
                dict(
                    **ctx,
                    original_participant_groups=sum(t["applied"] for t in oldchanges),
                    original_meetings_changed=sum(
                        len(t.get("events", [])) for t in oldchanges
                    ),
                    invitations=sum(t["kind"] == "invitation" for t in texts.values()),
                    followups=len(oldmail),
                    edits=len(judged),
                    revised_preferred=sum(
                        t["preferred"] == "after" for t in judged.values()
                    ),
                    original_preferred=sum(
                        t["preferred"] == "before" for t in judged.values()
                    ),
                    equal=sum(t["preferred"] == "equal" for t in judged.values()),
                    disagreement=sum(
                        t["preferred"] == "disagreement" for t in judged.values()
                    ),
                    conflict_to_consistent=sum(
                        t["before_score"] == "conflict"
                        and t["after_score"] == "consistent"
                        for t in judged.values()
                    ),
                    consistent_to_unsupported=sum(
                        t["before_score"] == "consistent"
                        and t["after_score"] == "unsupported"
                        for t in judged.values()
                    ),
                    participant_changes=sub["contacts"],
                    meetings_with_new_participant=sub["contacts_occurrences"],
                    time_choices=sub["time"],
                    moved_meetings=sub["time_occurrences"],
                    continuation_emails=sub["continuity"],
                    meeting_preference=acts["overall"]["preference"],
                    head_to_head=h["preference"],
                )
            )
    for key in [
        "participant_changes",
        "meetings_with_new_participant",
        "time_choices",
        "moved_meetings",
        "continuation_emails",
        "edits",
        "followups",
        "invitations",
    ]:
        ct[key] = sum(x[key] for x in history)
    for k, v in words.items():
        ct[k + "_median_words"] = statistics.median(v)
    ct["usd"] = sum(t["usd"] for t in costs)
    ct["resolved_calls"] = len(costs)
    ct["distinct_snapshots"] = len(set(m["sha256"] for m in manifest))
    for k, v in dict(
        history=history,
        graphs=manifest,
        judged_messages=records,
        activity_preferences=decisions,
        reviewed_messages=edits,
        usage=costs,
        delayed_followups=delayed,
    ).items():
        csvout(dest, k, v)
    (dest / "totals.json").write_text(json.dumps(ct, indent=2, sort_keys=True))
    print(json.dumps(ct, indent=1, sort_keys=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dest", type=Path)
    summarize(p.parse_args().dest)
