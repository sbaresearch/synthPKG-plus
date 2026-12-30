"""Recompute paired metrics from records, export stable RDF IDs and account for paid requests once."""

import argparse
import json
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from rdflib import Dataset, Literal, URIRef
from rdflib.namespace import FOAF

from journal import measure as m
from journal.common import findings, read, save, table
from paired100.inputs import CONFIG, OUT, sample
from paired100.run import ROOT, fb


def export(path, plan, meta, mode, rows):
    source = m.graph(plan, rows)
    owner = URIRef(meta["uri"])
    names = {
        m.D.person: owner,
        **{m.C[k]: URIRef(uri) for k, uri in meta["contact_uris"].items()},
    }
    domain = f"{owner}/paired-q1-2024/{mode}/"

    def uri(x):
        if not isinstance(x, URIRef):
            return x
        if x in names:
            return names[x]
        if x.startswith(str(m.D)):
            return URIRef(domain + x[len(str(m.D)) :])
        return x

    target = Dataset()
    for s, p, o, g in source.quads((None, None, None, None)):
        target.graph(g).add((uri(s), p, uri(o)))
    # Profile facts are inputs. Do not copy any of the original PKG-100 outcomes or answer keys.
    private = target.graph(m.PRIVATE)
    private.add((owner, FOAF.name, Literal(meta["name"])))
    private.add((owner, m.S.jobTitle, Literal(plan["job"])))
    private.add((owner, m.S.homeLocation, Literal(plan["home"])))
    target.serialize(destination=path, format="nquads")
    loaded = Dataset()
    loaded.parse(path, format="nquads")
    assert set(loaded.quads((None, None, None, None))) == set(
        target.quads((None, None, None, None))
    )
    g = loaded.graph(m.OBS)
    assert set(g.objects(owner, m.SP.hasEvent)) == {
        uri(m.R[r["id"]]) for r in rows if r["kind"] == "meeting"
    }
    assert not findings(g, m.shapes())
    for r in rows:
        rec = uri(m.R[r["id"]])
        if r.get("about"):
            assert (
                rec,
                m.S.reservationFor if r["kind"] == "booking" else m.S.about,
                uri(m.R[r["about"]]),
            ) in g
        if r.get("contact"):
            assert (
                rec,
                m.S.sender if r["kind"] == "message" else m.S.attendee,
                names[m.C[r["contact"]]],
            ) in g
    return len(g)


def score(profile, mode, stage, dest, plan, meta, schedule, records, stored):
    nq = dest / (stage + ".nq")
    n = export(nq, plan, meta, mode, records)
    score = m.evaluate(plan, records, m.graph(plan, records), conditioning=schedule)
    assert json.loads(json.dumps(score)) == stored
    assert n == score["triples"]
    msgs = [x for x in records if x["kind"] == "message"]
    mtgs = [x for x in records if x["kind"] == "meeting" and x.get("contact")]
    topics = {r.get("about") for r in msgs}
    counts = score["rules"]
    return dict(
        persona=profile,
        method=mode,
        stage=stage,
        meetings=len(mtgs),
        with_message=sum(r["id"] in topics for r in mtgs),
        physical=score["descriptives"]["physical_meetings"],
        matching_visit=counts["visit_link"].get("pass", 0),
        messages=len(msgs),
        date_and_time=sum(
            all(
                score["ledger"].get(k + "|" + r["id"]) == "pass"
                for k in ("message_date", "message_time")
            )
            for r in msgs
        ),
        meeting_overlap_pairs=score["descriptives"]["overlap_pairs"],
        during_trip=counts["away"].get("flag", 0),
        weekly_slot_deviation=counts["weekly_slot"].get("flag", 0),
        shacl_findings=len(score["shacl"]),
        observed_triples=n,
    )


def main(dest):
    dest.mkdir(exist_ok=True, parents=True)
    total, changes, judgments, calendar = [], [], [], []
    accounting = {}
    for p, plan, meta in sample():
        for arm in ["Rule", "LLM"]:
            folder = ROOT / f"{p.id}_{arm}_01"
            out = dest / p.id / arm
            out.mkdir(exist_ok=True, parents=True)
            assert read(folder / "input.json") == json.loads(
                json.dumps(dict(plan=plan, meta=meta))
            )
            for f in (
                "input",
                "before",
                "after",
                "messages",
                "assessment",
                "schedule",
                "message-review",
                "message-guard",
                "writer-checks",
                "generation-checks",
                "before-score",
                "after-score",
                "activity-review",
            ):
                shutil.copyfile(folder / (f + ".json"), out / (f + ".json"))
            records = {}
            for stage in ["before", "after"]:
                records[stage] = read(folder / (stage + ".json"))
                total.append(
                    score(
                        p.id,
                        arm,
                        stage,
                        out,
                        plan,
                        meta,
                        read(folder / "schedule.json"),
                        records[stage],
                        read(folder / (stage + "-score.json")),
                    )
                )
            old = {x["id"]: x for x in records["before"]}
            current = {x["id"]: x for x in read(folder / "messages.json")}
            final = {x["id"]: x for x in records["after"]}
            assert old.keys() == current.keys() == final.keys()
            assess = read(folder / "assessment.json")
            message_ids = {k for k in old if old[k] != current[k]}
            assert set(assess["messages"]) == message_ids
            for k in sorted(message_ids):
                ev = old[old[k]["about"]]
                result = assess["messages"][k]
                judgments.append(
                    dict(
                        persona=p.id,
                        method=arm,
                        identifier=k,
                        meeting=ev["text"],
                        place=ev["place"],
                        date=ev["start"],
                        before=old[k]["text"],
                        after=current[k]["text"],
                        contradiction_before=result["before"],
                        contradiction_after=result["after"],
                        more_useful=result["preferred"],
                    )
                )
            activity = read(folder / "activity-review.json")
            meetings_changed = [
                x
                for x in final
                if current[x] != final[x] and current[x]["kind"] == "meeting"
            ]
            for k in meetings_changed:
                a, b = current[k], final[k]
                changes.append(
                    dict(
                        persona=p.id,
                        method=arm,
                        meeting=k,
                        title=a["text"],
                        when=a["start"],
                        place=a["place"],
                        original_contact=plan["contacts"][a["contact"]][1],
                        revised_contact=plan["contacts"][b["contact"]][1],
                    )
                )
            delta = m.delta(
                read(folder / "before-score.json"), read(folder / "after-score.json")
            )
            calendar.append(
                dict(
                    persona=p.id,
                    method=arm,
                    message_edits=len(message_ids),
                    changes_accepted=len(activity["accepted"]),
                    meetings_changed=len(meetings_changed),
                    meeting_times_changed=sum(
                        current[k]["start"] != final[k]["start"]
                        for k in meetings_changed
                    ),
                    places_changed=sum(
                        current[k]["place"] != final[k]["place"]
                        for k in meetings_changed
                    ),
                    calendar_preference=assess["calendar"]["outcome"],
                    flags_cleared=len(delta["repaired"]),
                    flags_introduced=len(delta["new_flags"])
                    + len(delta["new_conflicts"]),
                    lost_flags=len(delta["lost_flags"]),
                )
            )
            for line in (folder / "requests.jsonl").read_text().splitlines():
                req = json.loads(line)
                v = (p.id, arm, req["step"])
                assert accounting.setdefault(req["key"], v) == v
    costs = defaultdict(Counter)
    ledger = read(ROOT / "spending.json")
    assert not any(x["pending"] for x in ledger)
    assert {x["key"] for x in ledger} == set(accounting)
    for r in ledger:
        pair = accounting[r["key"]]
        answer = read(ROOT / "responses" / (r["key"] + ".json"))
        assert r["usage"] == answer["usage"]
        assert r["usd"] == fb.cross.cost(r["model"], answer["usage"])
        costs[(*pair, answer["resolved_model"])].update(
            dict(calls=1, usd=r["usd"], seconds=r["seconds"], **r["usage"])
        )
    sums = [
        dict(
            persona=pers,
            method=arm,
            step=step,
            model=model,
            calls=x["calls"],
            input_tokens=x["input_tokens"],
            output_tokens=x["output_tokens"],
            usd=round(x["usd"], 9),
            api_seconds=round(x["seconds"], 3),
        )
        for (pers, arm, step, model), x in sorted(costs.items())
    ]
    for name, data in [
        ("metrics", total),
        ("summary", calendar),
        ("meeting-changes", changes),
        ("message-review", judgments),
        ("costs", sums),
    ]:
        table(dest / (name + ".csv"), data)
    save(
        dest / "settings.json",
        dict(
            pilot=CONFIG,
            rates_per_million_input_output=fb.cross.RATES,
            source_sha256=read(OUT / "source/hashes.json"),
        ),
    )
    print(
        "calls",
        len(ledger),
        "USD",
        sum(x["usd"] for x in sums),
        "linear 100",
        sum(x["usd"] for x in sums) * 100 / 3,
    )
    print("orders", Counter((x["method"], x["more_useful"]) for x in judgments))
    print("meeting changes", len(changes), "edits", len(judgments))
    for mode in ("Rule", "LLM"):
        for stage in ("before", "after"):
            print(
                mode,
                stage,
                dict(
                    sum(
                        (
                            Counter({k: v for k, v in x.items() if isinstance(v, int)})
                            for x in total
                            if x["stage"] == stage and x["method"] == mode
                        ),
                        Counter(),
                    )
                ),
            )
    print(
        "total cost by stage",
        {
            s: round(sum(x["usd"] for x in sums if x["step"] == s), 6)
            for s in set(x["step"] for x in sums)
        },
    )
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    main(parser.parse_args().destination)
