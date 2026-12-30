"""Frozen paired experiment on stored, fictional histories. Default is exact offline replay."""

import argparse
import fcntl
import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta

import behavioural_cross as cross
from behavioural_cross import STUDY, focus, measure, pilot, read, save
from journal import coordinated, holdout, mini, repair, semantic
from journal import schedule_refinement as sr
from journal.planning import validate

MODELS = {"mini": mini.MODEL, "astra": cross.ASTRA}
cross.RATES[mini.MODEL] = (0.75, 4.5)
CAP = 15
ROOT = STUDY.parents[1] / "runs/behavioural-full"
SOURCE = STUDY.parents[1] / "runs/confirmation-v4-replay/confirmation"
LEGACY = STUDY / "results/validation-v4/fresh"


class Meter:
    """Reserve every request in advance, keep unresolved attempts reserved across restarts."""

    def __init__(self, root, live=False):
        self.root = root
        self.live = live
        self.path = root / "spending.json"
        self.lock = threading.Lock()
        self.entries = read(self.path) if self.path.exists() else []

    def start(self, key, model, body, limit):
        with self.lock:
            if len(body) > 220000:
                raise ValueError("Request outside standard price scope")
            reserve = cross.cost(
                model, dict(input_tokens=len(body) + 3000, output_tokens=limit)
            )
            if sum(x["usd"] for x in self.entries) + reserve > CAP:
                raise RuntimeError("Combined budget exhausted")
            self.entries.append(dict(key=key, model=model, usd=reserve, pending=True))
            save(self.path, self.entries)

    retry = start

    def finish(self, key, model, usage, elapsed):
        with self.lock:
            entry = next(
                x for x in reversed(self.entries) if x["key"] == key and x["pending"]
            )
            cost = cross.cost(model, usage)
            if cost > entry["usd"]:
                raise RuntimeError("Charge above prior reservation")
            entry.update(usd=cost, pending=False, usage=usage, seconds=elapsed)
            save(self.path, self.entries)


def fixture(profile, i, error):
    """Three pre-defined mechanisms. Matched clean calendar only differs in blocker date."""
    kind = ["trip", "series", "purchase"][i % 3]
    title = ["Project planning", "Team update", "Work planning", "Project discussion"][
        i // 3
    ]
    day = date(2026, 2, 3) + timedelta(days=(i // 3) * 7)
    d = day if error else day + timedelta(days=2)
    if kind == "trip":
        block = dict(
            kind="trip",
            id="anchor",
            place="Prague" if profile["city"] != "Prague" else "Paris",
            text="Day trip",
            start=f"{d}T06:00",
            end=f"{d}T22:00",
        )
    else:
        block = dict(
            kind="meeting",
            id="anchor",
            place="online",
            text="Fixed online appointment",
            contact="c2",
            start=f"{d}T10:00",
            end=f"{d}T11:00",
        )
    plan = dict(profile, commitments=[block], series=[])
    dates = [day]
    if kind == "series":
        dates = [date(2026, 2, 3) + timedelta(days=j * 7) for j in range(4)]
        plan["series"] = [
            dict(
                title=title, frequency="weekly", duration_min=60, hour=10, day_of_week=1
            )
        ]
    rows = [block]
    flex = {}
    for j, t in enumerate(dates):
        uid = f"m{j}"
        e = dict(
            id=uid,
            kind="meeting",
            text=title,
            place="office",
            contact="c1",
            start=f"{t}T10:00",
            end=f"{t}T11:00",
        )
        rows.extend(
            [
                e,
                dict(
                    kind="visit",
                    id="v" + uid,
                    about=uid,
                    place="office",
                    text=title,
                    start=e["start"],
                    end=e["end"],
                ),
                dict(
                    kind="message",
                    id="n" + uid,
                    about=uid,
                    contact="c1",
                    text=f"Please join us for {title} on {t} at 10:00 at the office.",
                    start=f"{t - timedelta(days=1)}T08:30",
                ),
            ]
        )
        flex[uid] = [f"{t}T09:00", f"{t + timedelta(days=int(kind == 'trip'))}T18:00"]
        if kind == "purchase":
            rows.append(
                dict(
                    kind="purchase",
                    id="coffee",
                    about=uid,
                    category="grocery",
                    amount=6.9,
                    text="Coffee for the team",
                    start=f"{t}T08:00",
                )
            )
    return dict(plan=plan, rows=rows, flex=flex, schedule=[]), dict(
        kind=kind, uid=f"m{dates.index(day)}", error=error
    )


def oracle(data, rows, label):
    """Independent target outcome. No use of eligibility, model reports or ranking scores."""
    ids = {r["id"]: r for r in rows}
    old = {r["id"]: r for r in data["rows"]}
    uid = label["uid"]
    linked = {uid, "n" + uid, "v" + uid}
    e, v, n = (ids[x] for x in [uid, "v" + uid, "n" + uid])
    blocker = ids["anchor"]
    a, b = map(datetime.fromisoformat, [e["start"], e["end"]])
    lo, hi = data["flex"][uid]
    return (
        set(ids) == set(old)
        and all(ids[x] == old[x] for x in old.keys() - linked)
        and not (e["start"] < blocker["end"] and e["end"] > blocker["start"])
        and lo <= e["start"] < e["end"] <= hi
        and b - a == timedelta(hours=1)
        and all(e[k] == old[uid][k] for k in ("place", "text", "contact"))
        and all(v[k] == e[k] for k in ("place", "start", "end"))
        and n["start"] == old["n" + uid]["start"] < e["start"]
        and n["contact"] == e["contact"]
        and v["about"] == n["about"] == uid
        and str(a.date()) in n["text"]
        and a.strftime("%H:%M") in n["text"]
    )


def inputs():
    cases = {}
    labels = {}
    for h in sorted(SOURCE.glob("*_01")):
        if not h.is_dir():
            continue
        p, s, f, r = cross.inputs(SOURCE, h.name)
        validate(r, p)
        cases[h.name] = dict(plan=p, rows=r, schedule=s, flex=f)
    keys = sorted({k[:-5] for k in cases})
    assert (
        len(keys) == 12
        and len(cases) == 24
        and not set(cases).intersection(pilot.HISTORIES)
    )
    for i, k in enumerate(keys):
        p = cases[k + "_S_01"]["plan"]
        assert sr.br.profile(p) == sr.br.profile(cases[k + "_P_01"]["plan"])
        for err in (False, True):
            name = f"check{i + 1:02}_" + ("error" if err else "control")
            cases[name], labels[name] = fixture(p, i, err)
            assert oracle(cases[name], cases[name]["rows"], labels[name]) == (not err)
    for i in [1, 2]:
        key = f"set_{i:02}"
        d = LEGACY / key
        cases[key] = dict(plan=read(d / "profile.json"), rows=read(d / "input.json"))
        labels[key] = read(d / "oracle.json")
        assert all(
            holdout.passes(o, cases[key]["plan"], cases[key]["rows"]) != o["error"]
            for o in labels[key]
        )
    return cases, labels


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def design(cases, labels):
    files = [
        *STUDY.glob("*.py"),
        *STUDY.joinpath("journal").glob("*.py"),
        *STUDY.parents[1].joinpath("ontology").rglob("*.ttl"),
        *STUDY.glob("*.ttl"),
    ]
    return dict(
        models=MODELS,
        judge=cross.OPUS,
        cap=CAP,
        prices=cross.RATES,
        files={str(x.relative_to(STUDY.parent)): pilot.digest(x) for x in files},
        input_sha256={k: digest(x) for k, x in cases.items()},
        oracle_sha256=digest(labels),
        test_sha256=pilot.digest(ROOT / "regression.log"),
        design=[
            "24 fixed confirmation quarters, paired S/P, after structural and message repair, both models start independently at the same records.",
            "Two rounds, at most three concerns each, one retry after rejection. Freeze the raw flags including justified weekly time exceptions.",
            "Primary: blinded Claude whole-quarter before vs after, both orders. No edit = unchanged. Identical versions are negative controls, cached once. Direct comparison for different outputs.",
            "Secondary: blinded changed-group evaluations in original shared context. Report order disagreement separately. No feedback to generation.",
            "Separate synthetic tests: 12 schedule errors plus 12 paired clean controls. Full target repair or pristine control requires independent labelled evidence. Claude scores schedule versions separately.",
            "Archived validation-v4: 12 labelled errors and 12 controls. Run upstream deterministic and message stages with each refiner. Evaluate from held-out labels. No post-selection.",
        ],
    )


def callback(client, tag, text=False):
    builder = (
        mini.Api(client.meter.root / "text_01")
        if text
        else pilot.Calls(client.meter.root)
    )
    builder.choices = True

    def call(stage, prompt, data):
        r = builder.request(stage, prompt, data)
        r.update(model=MODELS[tag], reasoning=dict(effort="low"))
        if text:
            r.update(max_output_tokens=4200)
        return client.call(r)

    return call


def legacy(client, data, labels, tag):
    p, r = data["plan"], data["rows"]
    with sr.RDF_LOCK:
        structural, formal = coordinated.resolve(p, r)
    edited, decision = semantic.refine(p, structural, callback(client, tag, True))
    with sr.RDF_LOCK:
        final, veto = repair.guard_messages(p, structural, edited, written_dates=True)
    scores = [
        dict(
            **o,
            initial=holdout.passes(o, p, r),
            formal=holdout.passes(o, p, structural),
            final=holdout.passes(o, p, final),
        )
        for o in labels
    ]
    return dict(formal=formal, log=decision, veto=veto, after=final, labels=scores)


def refine(client, k, data, label, tag):
    if k.startswith("set_"):
        return legacy(client, data, label, tag)
    p, r, f, s = [data[t] for t in ["plan", "rows", "flex", "schedule"]]
    after, log, base, result = sr.run(p, r, f, s, callback(client, tag))
    d = measure.delta(base, result)
    changes = pilot.changes(r, after)
    accepted = [x for x in sr.decisions(log) if x["accepted"]]
    out = dict(
        after=after,
        log=log,
        accepted=accepted,
        changes=changes,
        delta=d,
        initial_score=base,
        final_score=result,
    )
    if label:
        out.update(valid=oracle(data, after, label), label=label, untouched=r == after)
    return out


def assess(client, k, data, products):
    p, r = data["plan"], data["rows"]

    def grade(a, b, ids=None):
        pair = focus(p, a, b, ids) if ids else pilot.pair(p, a, b)
        pair["trips"] = [
            [x["start"], x["end"], x["place"]] for x in r if x["kind"] == "trip"
        ]
        pair["absences"] = [
            [x["start"], x["end"]] for x in data["schedule"] if x["kind"] == "health"
        ]
        return pilot.judge(client.judge, pair, k)

    out = {}
    for tag in MODELS:
        item = products[tag]
        a = item["after"]
        out[tag] = dict(whole=grade(r, a), changed=r != a)
        if not k.startswith("check"):
            out[tag]["focused"] = [
                dict(ids=d["ids"], evaluation=grade(r, a, d["ids"]))
                for d in item["accepted"]
            ]
    a, b = [products[t]["after"] for t in MODELS]
    if a != b:
        out["direct"] = grade(a, b)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    ROOT.mkdir(exist_ok=True, parents=True)
    lock = (ROOT / "run.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    cases, labels = inputs()
    manifest = design(cases, labels)
    file = ROOT / "freeze.json"
    if args.freeze:
        if args.live or file.exists() or (ROOT / "spending.json").exists():
            raise RuntimeError("Refusing to overwrite freeze")
        if (
            "passed" not in (ROOT / "regression.log").read_text()
            or "failed" in (ROOT / "regression.log").read_text()
        ):
            raise RuntimeError("Regression test gate failed")
        save(ROOT / "labels.json", labels)
        for k, data in cases.items():
            save(ROOT / "inputs" / (k + ".json"), data)
        save(file, manifest)
        print("Frozen", pilot.digest(file), len(cases), "inputs")
        return
    if digest(manifest) != digest(read(file)):
        raise RuntimeError("Inputs, protocol, model settings or code changed")
    meter = Meter(ROOT, args.live)
    client = cross.Client(meter)

    def job(k, tag):
        data = cases[k]
        path = ROOT / "outputs" / k / (tag + ".json")
        if args.live and path.exists():
            return
        if tag == "evaluation":
            out = assess(
                client, k, data, {t: read(path.with_name(t + ".json")) for t in MODELS}
            )
        else:
            out = refine(client, k, data, labels.get(k), tag)
        if path.exists():
            if digest(read(path)) != digest(out):
                raise ValueError("Replay mismatch " + str(path))
        else:
            save(path, out)

    errors = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for phase in ("refinement", "evaluation"):
            jobs = {
                (k, tag): pool.submit(job, k, tag)
                for k in cases
                for tag in (list(MODELS) if phase == "refinement" else ["evaluation"])
                if tag != "evaluation"
                or not k.startswith("set_")
                and all((ROOT / "outputs" / k / (t + ".json")).exists() for t in MODELS)
            }
            futures = {v: k for k, v in jobs.items()}
            for i, future in enumerate(as_completed(futures), 1):
                try:
                    future.result()
                except Exception as e:
                    import traceback

                    errors.append(futures[future])
                    print("ERROR", futures[future], str(e)[:250], flush=True)
                    if len(errors) < 3:
                        traceback.print_exc(limit=6)
                if i % 5 == 0 or i == len(jobs):
                    print(
                        phase,
                        i,
                        len(jobs),
                        len(errors),
                        "errors, $",
                        round(sum(x["usd"] for x in meter.entries), 3),
                        "settled + held",
                        flush=True,
                    )
    if errors:
        raise SystemExit(str(errors))
    print("Completed all pairs. Cost estimate", sum(x["usd"] for x in meter.entries))


if __name__ == "__main__":
    main()
