"""Reproducible runs. No model is substituted when a call fails."""

import time

from .common import read, save, table
from .measure import delta, evaluate, graph
from .planning import profiles, prompted, rule_records, setup, validate


def project(raw):
    """Keep distinct observed records. Repeated copies of the same linked visit count once."""
    seen = {}
    records = []
    aliases = []
    for r in raw:
        if r["kind"] in ("sensor", "health"):
            continue
        if r["kind"] == "visit" and r.get("about"):
            key = tuple(sorted((k, v) for k, v in r.items() if k != "id"))
            if key in seen:
                aliases.append(dict(id=r["id"], same_as=seen[key], activity=r["about"]))
                continue
            seen[key] = r["id"]
        records.append(r)
    return records, aliases


def collect(out):
    rows = []
    for path in sorted(out.glob("*/*/scores.json")):
        if not (path.parent.parent / "complete.json").exists():
            continue
        r = read(path)
        keys = path.relative_to(out).parts
        e = r["evidence"]
        row = dict(
            history=keys[0],
            version=keys[1],
            triples=r["triples"],
            records=sum(r["records"].values()),
            shacl=len(r["shacl"]),
            meeting=int(e["meeting_ok"]),
            trip=int(e["trip_ok"]),
        )
        for k, counts in r["rules"].items():
            for field in ("flag", "pass", "exception", "missing"):
                row[k + "_" + field] = counts.get(field, 0)
        rows.append(row)
    if rows:
        table(out / "measurements.csv", rows)
    return rows


def run(
    out,
    months=12,
    runs=10,
    models=None,
    profile=None,
    *,
    seed_offset=0,
    protocol=1,
    only=None,
    cohort=None,
):
    if not 0 <= seed_offset <= 1000000000:
        raise ValueError("Choose a non-negative seed offset up to 1000000000")
    if not 1 <= runs <= 10:
        raise ValueError("Choose between one and ten replicates")
    out.mkdir(parents=True, exist_ok=True)
    keys = list(cohort) if cohort else (list(profiles()) if not profile else [profile])
    if not cohort and not set(keys) <= set(profiles()):
        raise ValueError("Choose a selected profile")
    spec = dict(
        months=months,
        runs=runs,
        profiles=keys,
        mode="matched" if models else "offline-schedule",
    )
    if protocol not in (1, 2, 3, 4, 5):
        raise ValueError("Unknown study protocol")
    if protocol >= 2:
        spec["protocol"] = protocol
    if seed_offset:
        spec["seed_offset"] = seed_offset
    if (out / "design.json").exists() and read(out / "design.json") != spec:
        raise ValueError("Use a new directory for a different study design")
    if not (out / "design.json").exists():
        save(out / "design.json", spec)
    for key in keys:
        if only and not only.startswith(key + "_"):
            continue
        if cohort:
            p, plan, assigned_seed = cohort[key]
        else:
            p, plan = setup(key, months, 771 + seed_offset)
        if not cohort and protocol >= 2:
            from .setting import prepare

            p, plan = prepare(p, plan)
        if protocol == 5:
            import journal_v5

            p, plan = journal_v5.prepare(p, plan)
        for rep in range(1, runs + 1):
            seed = assigned_seed if cohort else 72000 + seed_offset + rep
            for arm in ["S", "P"] if models else ["S", "no_blocks"]:
                root = out / f"{key}_{arm}_{rep:02d}"
                if only is not None and root.name != only:
                    continue
                if (root / "complete.json").exists():
                    continue
                print(root.name, flush=True)
                t0 = time.monotonic()
                save(root / "profile.json", plan)
                try:
                    if models:
                        from .refinement import refine, write

                        call = models(root)
                        if protocol == 5:
                            call.notice_policy = "safeguarded"
                    raw = (
                        prompted(plan, call, coordinated=protocol >= 3)
                        if arm == "P"
                        else rule_records(
                            p,
                            plan,
                            seed,
                            ablate=arm == "no_blocks",
                            coordinated=protocol >= 3,
                        )
                    )
                    validate(raw, plan)
                    if protocol >= 4:
                        from . import draft

                        save(root / "proposals.json", raw)
                        raw, log = draft.reconcile(plan, raw)
                        save(root / "schedule-log.json", log)
                    save(root / "schedule.json", raw)
                    # Sensor and illness records condition scheduling only.
                    rows = [x for x in raw if x["kind"] not in ("sensor", "health")]
                    if protocol >= 2:
                        rows, aliases = project(raw)
                        save(root / "duplicate-visits.json", aliases)
                    if models:
                        source = rows
                        rows = write(source, plan, call)
                        if protocol >= 4:
                            from .writer_audit import protect

                            save(root / "writer.json", rows)
                            rows, checks = protect(plan, source, rows)
                            save(root / "writer-log.json", checks)
                    ds = graph(plan, rows)
                    t1 = time.monotonic()

                    def record(version, rows, ds):
                        save(root / version / "records.json", rows)
                        ds.serialize(
                            destination=root / version / "dataset.nq", format="nquads"
                        )
                        result = evaluate(plan, rows, ds, conditioning=raw)
                        save(root / version / "scores.json", result)
                        return result

                    before = record("initial", rows, ds)
                    t2 = time.monotonic()
                    if models:
                        if protocol >= 2:
                            from . import repair

                            if protocol >= 3:
                                from . import coordinated

                                agenda = coordinated.policy(plan, raw)
                                save(root / "flexible.json", agenda["flexible"])
                                structural, formal = coordinated.resolve(
                                    agenda, rows, raw
                                )
                            else:
                                structural, formal = repair.resolve(plan, rows)
                            save(root / "formal-log.json", formal)
                            middle = record(
                                "structural", structural, graph(plan, structural)
                            )
                            if protocol >= 4:
                                from . import semantic

                                revised, log = semantic.refine(plan, structural, call)
                            else:
                                revised, log = repair.refine(plan, structural, call)
                            model_score = record("model", revised, graph(plan, revised))
                            revised, veto = repair.guard_messages(
                                plan,
                                structural,
                                revised,
                                written_dates=protocol >= 4,
                                protected_topics={
                                    r["id"]: r["text"]
                                    for r in raw
                                    if r["kind"] == "meeting"
                                }
                                if protocol == 5 or getattr(call, "protect_cues", False)
                                else None,
                            )
                            save(root / "guard-log.json", veto)
                            save(root / "structural-delta.json", delta(before, middle))
                        else:
                            revised, log = refine(plan, rows, call)
                        save(root / "decisions.json", log)
                        after = record("revised", revised, graph(plan, revised))
                        save(root / "paired.json", delta(before, after))
                        if protocol >= 2:
                            save(root / "model-delta.json", delta(middle, model_score))
                            save(root / "guard-delta.json", delta(model_score, after))
                    save(
                        root / "complete.json",
                        dict(
                            seed=seed if arm != "P" else None,
                            profile=key,
                            arm=arm,
                            replicate=rep,
                            generation_s=t1 - t0,
                            initial_evaluation_s=t2 - t1,
                            revision_and_evaluation_s=time.monotonic() - t2
                            if models
                            else None,
                        ),
                    )
                except Exception as e:
                    save(
                        root / "failure.json",
                        dict(
                            stage="incomplete",
                            reason=str(e),
                            elapsed=time.monotonic() - t0,
                        ),
                    )
                    raise
    if only is None:
        collect(out)
