"""Recompute the result tables directly from the exported datasets and review ledgers."""

import csv
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

read = lambda f: json.loads(f.read_bytes())


def write(p, rows):
    with p.open("w", encoding="utf-8-sig", newline="") as h:
        w = csv.DictWriter(
            h, fieldnames=list(dict.fromkeys(k for r in rows for k in r))
        )
        w.writeheader()
        w.writerows(rows)


def scan(f, a, story, expected):
    # Read actual serialized N-Quads. Date and destination are compared as simple ISO strings.
    from rdflib.util import from_n3

    counts = Counter()
    props = defaultdict(dict)
    trips = set()
    absence = set()
    booking = set()
    events = set()
    links = Counter()
    classes = Counter()
    digest = hashlib.sha256()
    series = {
        r["title"] for p in story.get("phases", {}).values() for r in p["routines"]
    }
    titles = Counter()
    with f.open("rb") as fp:
        for line in fp:
            digest.update(line)
            node, p, rem = line.split(b" ", 2)
            ob, ng, _ = rem.rsplit(b" ", 2)
            counts[ng[1:-1].decode()] += 1
            if p.endswith(b"#type>"):
                classes[ob] += 1
                if ob == b"<https://schema.org/Event>":
                    events.add(node)
            if p.endswith(b"/hasTrip>"):
                trips.add(ob)
            if p.endswith(b"/hasSickLeave>"):
                absence.add(ob)
            if p.endswith(b"/bookingForTrip>"):
                booking.add(ob)
            if p.endswith(b"/hasBooking>"):
                booking.add(node)
            if p.endswith(b"/about>"):
                links[ob] += 1
            if p.endswith(b"/name>") and series and ob.startswith(b'"'):
                nm = ob[1:].rsplit(b'"', 1)[0].decode()
                if nm in series:
                    titles[node] = nm
            if b"_trip_" in node or b"_planned_leave_" in node:
                if p.endswith((b"/startDate>", b"/endDate>", b"/destination>")):
                    props[node][p.rsplit(b"/", 1)[1][:-1].decode()] = str(
                        from_n3(ob.decode())
                    )
    assert digest.hexdigest() == a["sha256"], f
    assert {k: v for k, v in a["counts"].items() if v} == counts, f
    if expected:
        assert sorted(
            (
                props[n]["startDate"][:10],
                props[n]["endDate"][:10],
                props[n]["destination"].split(",")[0],
            )
            for n in trips
        ) == sorted((x["start"], x["end"], x["city"]) for x in expected["trips"]), f
        assert sorted(
            [props[n]["startDate"][:10], props[n]["endDate"][:10]]
            for n in absence
            if b"_planned_leave_" in n
        ) == sorted(expected["absences"]), f
    return dict(
        sha256=digest.hexdigest(),
        quads=sum(counts.values()),
        **{k.rsplit("/", 1)[1]: v for k, v in sorted(counts.items())},
        events=len(events),
        events_matching_planned_personal_titles=len(events & titles.keys())
        if story
        else "",
        trips=len(trips),
        trips_with_booking_link=len(trips & booking),
        sick_leaves=len(absence),
        phone_calls=classes[b"<https://w3id.org/synthpkg/CallEvent>"],
        shacl_violations=a["shacl"]["violations"],
    )


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    root = Path(os.environ["LONG_BATCH_DIR"])
    cfg = yaml.safe_load(Path("experiments/make/config/longitudinal.yaml").read_text())
    histories = []
    graphs = []
    cross = []
    msg = []
    cal = []
    usage = []
    trans = []
    controls = []
    pairs = []
    for case, d in enumerate(sorted(root.glob("long??"))):
        persona = cfg["profiles"][case]
        env = read(d / "environment.json")
        assert env == read(root.parent / "pkg6-v3" / d.name / "environment.json")
        ledger = read(d / "provider/spending.json")
        logs = {
            row["key"]: row["step"]
            for f in (d / "calls").glob("*/*/requests.jsonl")
            for row in map(json.loads, f.read_text().splitlines())
        }
        for r in ledger:
            assert not r["pending"]
            usage.append(
                dict(
                    id=d.name,
                    stage=logs.get(r["key"], "unmapped"),
                    model=r["model"],
                    usd=r["usd"],
                    **r.get("usage", {}),
                    seconds=r["seconds"],
                    hash=r["key"],
                )
            )
        for arm in ["Rule", "LLM"]:
            p = d / arm / d.name
            info = dict(
                id=d.name,
                method=arm,
                profile=persona["profile"],
                country=env["country"],
                seed=persona["seed"],
                persona_seed=env["seed"],
            )
            design = read(p / "design.json")
            assert (
                design["seed"] == env["seed"]
                and design["changes"]
                == read(d / "Rule" / d.name / "design.json")["changes"]
            )
            native = read(p / "audit.json")
            for j, record in enumerate(read(p / "day-comparison.json")):
                base, variant = [
                    ("unchanged", "first_only"),
                    ("first_only", "history"),
                ][j]
                audit = native[variant]
                delta = audit["earlier_comparison"]
                assert not audit["failures"] and not any(
                    delta[k] for k in ("modified", "lost", "added")
                )
                trans.append(
                    dict(
                        **info,
                        change=record["transition"],
                        from_date=record["start"],
                        until_exclusive=record["stop_exclusive"],
                        earlier_checked=delta["earlier"],
                        earlier_differences=0,
                        **{
                            k + "_" + v: record[w][k]
                            for k in [
                                "commute_days",
                                "work_in_person",
                                "work_virtual",
                                "local_shopping",
                                "personal",
                            ]
                            for w, v in [(base, "without"), (variant, "with")]
                        },
                    )
                )
            before = read(p / "before-audit.json")
            final = read(p / "final-audit.json")
            for ver, a in [("before", before), ("after", final)]:
                assert not a["failures"] and a["shacl"]["conforms"]
                g = scan(
                    p / (ver + ".nq"),
                    a,
                    read(d / "story.json") if arm == "LLM" else {},
                    read(d / "accepted-story.json") if arm == "LLM" else {},
                )
                graphs.append(dict(**info, version=ver, **g))
            bi, ai = graphs[-2:]
            assert (bi["private_truth"], bi["background_kg"]) == (
                ai["private_truth"],
                ai["background_kg"],
            )
            assert not final["new_conflicts"]
            a = {x["iri"]: x for x in read(p / "events-before.json")}
            ms = read(p / "judged-text.json")
            cs = read(p / "cross-judged.json")
            acs = read(p / "judged-activities.json")
            mc = Counter()
            tc = Counter()
            idx = read(p / "cross-input.json")["items"]
            for key, r in ms.items():
                if r["task"] == "identical":
                    controls.append(
                        dict(**info, task="message", key=key, result=r["preferred"])
                    )
                    continue
                assert r["task"] == "refinement"
                mc["changed"] += 1
                mc[r["preferred"]] += 1
                mc["corrected"] += (
                    r["before_score"] == "conflict" and r["after_score"] == "consistent"
                )
                mc["introduced"] += (
                    r["before_score"] == "consistent" and r["after_score"] == "conflict"
                )
                msg.append(
                    dict(
                        **info,
                        **{
                            k: r[k]
                            for k in (
                                "key",
                                "kind",
                                "before",
                                "after",
                                "before_score",
                                "after_score",
                                "preferred",
                            )
                        },
                        facts=json.dumps(r["facts"], ensure_ascii=False),
                        votes=json.dumps(r["judgments"], ensure_ascii=False),
                    )
                )
            assert mc["changed"] == sum(
                x["before"] != x["after"] for x in read(p / "text.json").values()
            )
            for key, r in acs.items():
                if key == "control":
                    controls.append(
                        dict(**info, task="calendar", key=key, result=r["preference"])
                    )
                    continue
                cal.append(
                    dict(
                        **info,
                        key=key,
                        kind=(r.get("item") or {}).get("type", "overall"),
                        result=r["preference"],
                        context=json.dumps(r.get("item"), ensure_ascii=False),
                        votes=json.dumps(r["votes"], ensure_ascii=False),
                    )
                )
            for key, r in cs.items():
                if key.startswith("control"):
                    controls.append(
                        dict(
                            **info, task="cross_domain", key=key, result=r["preference"]
                        )
                    )
            moved = {}
            trace = read(p / "cross-applied.json")
            for r in trace:
                k = r["key"]
                x = idx.get(k, {})
                ver = cs[k] if r["applied"] else {}
                if r["applied"]:
                    tc["applied"] += 1
                    tc[ver["preference"]] += 1
                    tc[r["action"]] += 1
                    if r["action"] == "time":
                        moved[x["nodes"][0]] = (k, ver["preference"])
                cross.append(
                    dict(
                        **info,
                        key=k,
                        action=r["action"],
                        applied=r["applied"],
                        before=r.get("before"),
                        after=r.get("after"),
                        proposed=r["value"],
                        context=json.dumps(x.get("data"), ensure_ascii=False),
                        reason=r["reason"],
                        verification=r.get("verification", ""),
                        veto=r.get("veto", ""),
                        preference=ver.get("preference", ""),
                        votes=json.dumps(ver.get("votes"), ensure_ascii=False),
                        targets=" ".join(x.get("nodes", [])),
                        records=" ".join(r.get("records", [])),
                    )
                )
            baseline = {x[0]: x for x in final["before_conflicts"]}
            post = {x[0]: x for x in final["final_conflicts"]}
            assert (
                len(baseline) == len(final["before_conflicts"])
                and baseline.keys() - post.keys() == moved.keys()
            )
            assert len(post) == len(final["final_conflicts"]) and all(
                baseline[k] == v for k, v in post.items()
            )
            for n, (_, day, s, t, e) in baseline.items():
                assert e.startswith("https://")
                ev = a.get(e, {})
                key, pref = moved.get(n, ("", ""))
                pairs.append(
                    dict(
                        **info,
                        date=day,
                        event_start=s,
                        event_end=t,
                        category=ev.get("category", "other"),
                        title=ev.get("subject", ""),
                        event=e,
                        call=n,
                        overlap_after=n in post,
                        edit=key,
                        preference=pref,
                    )
                )
            histories.append(
                dict(
                    **info,
                    calls=bi["phone_calls"],
                    overlaps_before=len(baseline),
                    overlaps_after=len(post),
                    cross_domain_proposed=len(trace),
                    cross_domain_applied=tc["applied"],
                    **{
                        k: tc[k]
                        for k in (
                            "time",
                            "add_home",
                            "retailer",
                            "activity",
                            "drop_guest",
                            "date",
                            "before",
                            "after",
                            "equal",
                            "uncertain",
                            "disagreement",
                        )
                    },
                    messages_reviewed=len(read(p / "text.json")),
                    **{
                        "message_" + k: mc[k]
                        for k in (
                            "changed",
                            "after",
                            "before",
                            "equal",
                            "corrected",
                            "introduced",
                            "disagreement",
                        )
                    },
                    calendar_preference=acs["overall"]["preference"],
                    shacl_before=bi["shacl_violations"],
                    shacl_after=ai["shacl_violations"],
                )
            )
    assert len(histories) == 12 and len(graphs) == 24
    for f, rows in [
        ("history", histories),
        ("graphs", graphs),
        ("cross-domain-edits", cross),
        ("messages", msg),
        ("calendars", cal),
        ("controls", controls),
        ("overlaps", pairs),
        ("transitions", trans),
        ("usage", usage),
    ]:
        write(out / (f + ".csv"), rows)
    totals = dict()
    for arm in ["Rule", "LLM", "combined"]:
        sub = [r for r in histories if arm == "combined" or r["method"] == arm]
        totals[arm] = {
            k: sum(r[k] for r in sub)
            for k, v in sub[0].items()
            if isinstance(v, int) and "seed" not in k
        }
        totals[arm]["preferences"] = {
            act: dict(
                Counter(
                    r["preference"]
                    for r in cross
                    if r["applied"]
                    and r["action"] == act
                    and (arm == "combined" or r["method"] == arm)
                )
            )
            for act in (
                "time",
                "retailer",
                "activity",
                "add_home",
                "date",
                "drop_guest",
            )
        }
    totals["identical_controls"] = {
        k: dict(Counter(r["result"] for r in controls if r["task"] == k))
        for k in ("message", "calendar", "cross_domain")
    }
    totals["metered_calls"] = len(usage)
    totals["estimated_incremental_usd"] = round(sum(r["usd"] for r in usage), 6)
    totals["models"] = dict(Counter(r["model"] for r in usage))
    (out / "totals.json").write_text(json.dumps(totals, indent=2) + "\n")
    print(
        totals["combined"],
        totals["identical_controls"],
        len(usage),
        totals["estimated_incremental_usd"],
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
