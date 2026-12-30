"""Read only PKG-100 profile inputs. No prior calendar records, trip choices or evaluation labels."""

import gzip
import hashlib
import json
import os
import zipfile
from dataclasses import replace
from datetime import date
from pathlib import Path

import journal_v5
import longitudinal_design as ld
from journal import planning, setting
from journal.common import read, save

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
OUT = Path(os.environ.get("PAIRED100_OUTPUT", STUDY.parents[1] / "runs/paired100"))
PKG = STUDY / "results/pkg-100-social"
CONFIG = read(HERE / "pilot.json")


def extract():
    folder = OUT / "source"
    folder.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(PKG / "PKG-100-reproduction.zip") as archive:
        cfg = archive.read("reference/longitudinal.yaml")
        (folder / "longitudinal.yaml").write_bytes(cfg)
        records = {}
        for i in range(1, 101):
            src = json.loads(archive.read(f"reference/long{i:02}/plan.json"))
            records[src["id"]] = {
                k: src[k]
                for k in (
                    "id",
                    "uri",
                    "age",
                    "template",
                    "locale",
                    "contexts",
                    "seed",
                    "hobbies",
                    "memberships",
                )
            }
    owners = {r["uri"]: k for k, r in records.items()}
    for record in records.values():
        record["network"] = {}
    # Read only stable profile and contact properties from the release.
    props = {
        b"http://xmlns.com/foaf/0.1/name": "name",
        b"https://w3id.org/synthpkg/contactRole": "role",
        b"https://w3id.org/synthpkg/interactionWeight": "weight",
    }
    with gzip.open(PKG / "PKG-100.nq.gz", "rb") as graph:
        for line in graph:
            if b"_contact_" not in line or b"/observed_pkg>" not in line:
                continue
            fields = line.split(b" ", 2)
            if len(fields) != 3 or fields[1][1:-1] not in props:
                continue
            uri = fields[0][1:-1].decode()
            owner = uri.partition("_contact_")[0]
            if owner not in owners:
                continue
            value, _ = json.JSONDecoder().raw_decode(fields[2].decode())
            records[owners[owner]]["network"].setdefault(uri, {})[
                props[fields[1][1:-1]]
            ] = value
    for r in records.values():
        assert r["network"], r["id"]
    save(folder / "inputs.json", records)
    save(
        folder / "hashes.json",
        {
            k: hashlib.file_digest((PKG / k).open("rb"), "sha256").hexdigest()
            for k in ["PKG-100-reproduction.zip", "PKG-100.nq.gz"]
        },
    )


def sample():
    path = OUT / "source/inputs.json"
    if not path.exists():
        extract()
    people = read(path)
    config = ld.load_config(OUT / "source/longitudinal.yaml")
    for template in CONFIG["templates"]:
        key = next(
            k
            for k in sorted(people, key=lambda v: int(v[4:]))
            if people[k]["template"] == template
        )
        yield make(people[key], config)


def make(src, config):
    start, end = map(date.fromisoformat, CONFIG["quarter"])
    if start != date(2024, 1, 1) or end != date(2024, 3, 31):
        raise ValueError("This adapter supports Q1 2024 only")
    p, _ = ld.specification(int(src["id"][4:]), config)
    ctx = src["contexts"][0]
    assert (p.id, p.age, p.seed, p.archetype, p.city, p.job_title, p.work_mode) == (
        src["id"],
        src["age"],
        src["seed"],
        src["template"],
        ctx["city"],
        ctx["occupation"],
        ctx["mode"],
    )
    assert not any(c["start"] <= str(end) for c in src["contexts"][1:])
    cfg = p.generation_config
    p = replace(
        p,
        generation_config=replace(
            cfg, timeline=dict(cfg.timeline, window_days=(end - start).days + 1)
        ),
    )
    net = src["network"]

    # Select distinct roles from the archived network. No selection on generated activities.
    def ranked(roles):
        return sorted(
            [i for i in net if net[i].get("role") in roles and "name" in net[i]],
            key=lambda i: (
                roles.index(net[i]["role"]),
                -float(net[i].get("weight", 0)),
                i,
            ),
        )

    personal = ranked(CONFIG["personal"])
    pro = ranked(CONFIG["professional"])
    other = ranked(
        sorted(
            {n["role"] for n in net.values() if "role" in n} - {"doctor", "colleague"}
        )
    )
    pool = []
    for group in (pro, pro, personal, pro):
        taken = {net[k]["role"] for k in pool}
        pool.append(
            next(
                k
                for k in [
                    *[x for x in group if net[x]["role"] not in taken],
                    *group,
                    *other,
                ]
                if k not in pool
            )
        )
    mapping = {f"c{i}": uri for i, uri in enumerate(pool, 1)}
    contacts = {k: [net[v]["name"], net[v]["role"]] for k, v in mapping.items()}
    active = lambda r: (
        r["start_date"] <= str(start)
        and (not r["end_date"] or r["end_date"] >= str(start))
    )
    hobbies = [x["name"] for x in src["hobbies"] if active(x)]
    clubs = [x["name"] for x in src["memberships"] if active(x)]
    lc = ld.get_locale(src["locale"])
    plan = dict(
        profile=src["locale"] + "-" + p.archetype,
        age=p.age,
        job=p.job_title,
        city=p.city,
        work_mode=p.work_mode,
        employer=ctx["employer"],
        home=ctx["home"],
        housing=ctx["housing"],
        commute_minutes=p.commute_duration_s // 60,
        start=str(start),
        end=str(end),
        contacts=contacts,
        commitments=[],
        pkg100=True,
        holiday_dates=sorted(
            str(d) for d in lc.get_holidays(start.year) if start <= d <= end
        ),
        shares={k: CONFIG["spending_weights"][k] for k in planning.CATEGORIES},
        meetings_per_quarter=cfg.calendar["meeting_count_90days"][p.archetype],
        memberships=clubs,
        dietary_preference=p.dietary_preference,
        personal_contacts=[k for k, v in mapping.items() if v in personal],
    )
    p, plan = setting.prepare(p, plan)
    plan["interests"] = list(
        dict.fromkeys([*hobbies, *(p.entertainment_preferences or [])])
    )
    plan["rules"] = plan["rules"].replace(" Do not copy the fixed commitments.", "")
    p, plan = journal_v5.prepare(p, plan)
    return (
        p,
        plan,
        dict(
            uri=src["uri"],
            source_id=p.id,
            name=p.name,
            seed=p.seed,
            contact_uris=mapping,
        ),
    )


if __name__ == "__main__":
    for p, plan, meta in sample():
        print(p.id, p.name, p.seed, plan["contacts"], plan["interests"])
