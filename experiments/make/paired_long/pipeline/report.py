"""Verify the frozen datasets and publish tidy tables. Counts are by decision unless noted."""

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml


def read(f):
    return json.loads(f.read_bytes())


def csv_table(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=list(dict.fromkeys(k for r in rows for k in r))
        )
        w.writeheader()
        w.writerows(rows)


def rows_for_graph(file, a):
    digest = hashlib.sha256()
    counts = Counter()
    with file.open("rb") as f:
        for line in f:
            digest.update(line)
            counts[
                line.rsplit(b" ", 2)[1].rsplit(b"/", 1)[-1].rstrip(b">").decode()
            ] += 1
    assert (
        digest.hexdigest() == a["sha256"]
        and not a["failures"]
        and a["shacl"]["conforms"]
    )
    expected = {k.split("/")[-1]: v for k, v in a["counts"].items() if v}
    assert expected == dict(counts), (file, counts, expected)
    return dict(
        sha256=digest.hexdigest(),
        quads=sum(counts.values()),
        **counts,
        violations=a["shacl"]["violations"],
    )


def report(root, cases):
    cfg = yaml.safe_load((root / "config.yaml").read_text())
    dest = root / "results"
    dest.mkdir(exist_ok=True)
    tables = defaultdict(list)
    summary = Counter()
    actions = defaultdict(Counter)
    controls = Counter()
    for i in sorted(cases):
        spec = cfg["profiles"][i - 1]
        d = root / f"long{i:02}"
        ledger = d / "provider/spending.json"
        for u in read(ledger) if ledger.exists() else []:
            assert not u["pending"]
            tables["usage"].append(
                dict(
                    person=d.name,
                    model=u["model"],
                    request=u["key"],
                    usd=u["usd"],
                    seconds=u["seconds"],
                )
            )
        for mode in ("Rule", "LLM"):
            p = d / mode / d.name
            base = dict(person=d.name, mode=mode)
            design = read(p / "design.json")
            calls = design["variants"]["history"]["calls"]
            comparisons = read(p / "audit.json")
            for variant, a in comparisons.items():
                assert not a["failures"], (p, variant, a["failures"])
                if variant == "unchanged" or not design["changes"]:
                    continue
                prev = a["earlier_comparison"]
                assert not any(prev[k] for k in ("modified", "added", "lost"))
                assert not any(
                    v["added"] or v["removed"]
                    for v in a["unaffected_finances"].values()
                )
                j = (
                    1
                    if variant == "first_only"
                    else int(variant.split("_")[1])
                    if variant.startswith("through_")
                    else len(design["changes"])
                )
                when, change, *_ = design["changes"][j - 1]
                ref = (
                    "unchanged"
                    if j == 1
                    else ("first_only" if j == 2 else "through_" + str(j - 1))
                )
                if ref not in comparisons:
                    continue
                for new, old in zip(a["windows"], comparisons[ref]["windows"]):
                    if new["start"] != str(when):
                        continue
                    assert old["start"] == new["start"]
                    x = dict(
                        **base,
                        change=change,
                        period_start=when,
                        end_exclusive=new["stop_exclusive"],
                        earlier_records_checked=prev["earlier"],
                    )
                    for k in (
                        "commute_days",
                        "work_in_person",
                        "work_virtual",
                        "work_email",
                        "personal",
                        "salary",
                        "rent",
                    ):
                        x[k + "_without"] = old[k]
                        x[k + "_with"] = new[k]
                    tables["transitions"].append(x)
            final = read(p / "final-audit.json")
            for stage, proof in [
                ("before", read(p / "before-audit.json")),
                ("after", final),
            ]:
                tables["graphs"].append(
                    dict(
                        **base,
                        stage=stage,
                        **rows_for_graph(p / (stage + ".nq"), proof),
                    )
                )
            applied = read(p / "decisions.json")
            votes = read(p / "ratings.json")
            assert len(applied) == len(
                read(p / "review-output.json")["proposal"]["edits"]
            )
            assert {str(x["seq"]) for x in applied if x["applied"]} == {
                k for k in votes if k.isnumeric()
            }
            items = read(p / "review-input.json")["items"]
            local = Counter()
            for k, x in votes.items():
                if k.startswith("control"):
                    controls[x["preference"]] += 1
                    tables["controls"].append(
                        dict(**base, key=k, preference=x["preference"])
                    )
            for r in applied:
                a = r["action"]
                item = items.get(r["key"], {})
                key = str(r["seq"])
                judge = votes.get(key, {})
                verdict = judge.get("preference", "rejected")
                actions[a][verdict] += 1
                local[verdict] += 1
                tables["edits"].append(
                    dict(
                        **base,
                        seq=key,
                        action=a,
                        source=r["key"],
                        context=json.dumps(item.get("data", []), ensure_ascii=False),
                        before=r.get("before", ""),
                        proposed=r["value"],
                        after=r.get("after", ""),
                        applied=r["applied"],
                        reason=r["reason"],
                        rejection=r.get("veto", ""),
                        events=r.get("events", ""),
                        messages=r.get("messages", ""),
                        visits=r.get("visits", ""),
                        preference=verdict,
                        votes=json.dumps(judge.get("votes", []), ensure_ascii=False),
                    )
                )
            text = [
                z
                for z in read(p / "judged-text.json").values()
                if z["task"] == "refinement"
            ]
            social_counts = Counter()
            for k, row in read(p / "judged-activities.json").items():
                if k in ("control", "overall"):
                    continue
                kind = row["item"]["type"]
                social_counts[kind] += 1
                if row["preference"] == "after":
                    social_counts[kind + "_preferred"] += 1
                tables["calendar"].append(
                    dict(
                        **base,
                        key=k,
                        kind=kind,
                        preference=row["preference"],
                        context=json.dumps(row["item"], ensure_ascii=False),
                        votes=json.dumps(row["votes"], ensure_ascii=False),
                    )
                )
            for row in text:
                tables["messages"].append(
                    dict(
                        **base,
                        **{
                            k: row[k]
                            for k in (
                                "key",
                                "kind",
                                "before",
                                "after",
                                "preferred",
                                "before_score",
                                "after_score",
                            )
                        },
                        facts=json.dumps(row["facts"], ensure_ascii=False),
                    )
                )
            current = final["after"]
            assert current["calls"] == calls.get("calls_proposed", 0)
            counts = dict(
                calls=current["calls"],
                moved_in_generation=calls.get("calls_rescheduled", 0),
                unresolved_placements=calls.get("calls_unresolved", 0),
                timed_call_activity_overlaps=current["activity"],
                call_journey_overlaps=current["journey"],
                call_call_overlaps=current["other_calls"],
                legacy_call_event_flags=final["overlaps_including_travel"],
                message_edits=len(text),
                message_preferred=sum(z["preferred"] == "after" for z in text),
                message_repairs=sum(
                    z["before_score"] == "conflict" and z["after_score"] == "consistent"
                    for z in text
                ),
                meeting_decisions=social_counts["meeting"],
                meeting_preferred=social_counts["meeting_preferred"],
                new_correspondence=social_counts["correspondence"],
                correspondence_preferred=social_counts["correspondence_preferred"],
                broader_proposed=len(applied),
                broader_applied=len(applied) - local["rejected"],
                broader_rejected=local["rejected"],
                **{
                    "preferred_" + k: local[k]
                    for k in ("after", "before", "uncertain", "equal", "disagreement")
                },
            )
            tables["history"].append(
                dict(
                    **base,
                    locale=spec["locale"],
                    profile=spec["profile"],
                    input_seed=spec["seed"],
                    **counts,
                )
            )
            summary.update(counts)
    for name in [
        "graphs",
        "history",
        "transitions",
        "controls",
        "edits",
        "usage",
        "calendar",
        "messages",
    ]:
        csv_table(dest / (name + ".csv"), tables[name])
    info = dict(
        people=len(cases),
        histories=len(tables["history"]),
        graphs=len(tables["graphs"]),
        transitions=len(tables["transitions"]),
        **summary,
        decisions_by_action=actions,
        identical_controls=controls,
        new_provider_calls=len(tables["usage"]),
        incremental_usd=round(sum(x["usd"] for x in tables["usage"]), 6),
    )
    (dest / "summary.json").write_text(
        json.dumps(info, indent=2, sort_keys=True) + "\n"
    )
    print(info, flush=True)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    report(root, [int(p.name[4:]) for p in root.glob("long[0-9][0-9]")])
