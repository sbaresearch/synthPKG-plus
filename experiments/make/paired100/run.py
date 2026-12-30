"""Run only the pre-selected three-person matched pilot. No API access unless --live is specified."""

import argparse
import hashlib
import json
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

import full_behaviour as fb
from journal import (
    coordinated,
    draft,
    experiment,
    measure,
    mini,
    planning,
    refinement,
    repair,
    semantic,
    writer_audit,
)
from journal.common import save
from paired100.inputs import CONFIG, OUT, sample

fb.CAP = min(5.0, CONFIG["combined_ceiling_usd"])
ROOT = OUT / "pilot"
LOCK = fb.sr.RDF_LOCK


class AuditClient(fb.cross.Client):
    def __init__(self, meter):
        super().__init__(meter)
        self.local = threading.local()

    def call(self, request):
        raw = json.dumps(
            request, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
        key = hashlib.sha256(raw).hexdigest()
        root = self.local.root
        item = dict(key=key, step=self.local.step, model=request["model"])
        with (root / "requests.jsonl").open("a") as dst:
            dst.write(json.dumps(item) + "\n")
        save(root / "requests" / (key + ".json"), request)
        return super().call(request)


class Call:
    calendar_windows = True
    notice_policy = "safeguarded"
    protect_cues = True

    def __init__(self, client, root):
        self.client, self.root = client, root
        self.builder = mini.Api(root)

    def __call__(self, stage, prompt, data):
        r = self.builder.request(stage, prompt, data)
        if any(
            s in r["instructions"]
            for s in (
                "journey in January",
                "Vienna commitment",
                "fixed review",
                "review during January",
            )
        ):
            raise ValueError("Leaked fixture")
        ans = self.client.call(r)
        if "records" in ans:
            return dict(
                records=[
                    {k: v for k, v in row.items() if v is not None}
                    for row in ans["records"]
                ]
            )
        return ans


def evaluate(plan, rows, raw):
    with LOCK:
        return measure.evaluate(plan, rows, measure.graph(plan, rows), conditioning=raw)


def compute(client, profile, method):
    person, plan, meta = profile
    key = meta["source_id"] + "_" + method + "_01"
    root = ROOT / key
    save(root / "input.json", dict(plan=plan, meta=meta))
    client.local.root = root
    call = Call(client, root)

    def step(name):
        client.local.step = name
        print(key, name, flush=True)

    step("planning")
    raw = (
        planning.rule_records(person, plan, meta["seed"], coordinated=True)
        if method == "Rule"
        else planning.prompted(plan, call, coordinated=True)
    )
    planning.validate(raw, plan)
    save(root / "proposals.json", raw)
    raw, log = draft.reconcile(plan, raw)
    save(root / "schedule.json", raw)
    save(root / "generation-checks.json", log)
    source, aliases = experiment.project(raw)
    save(root / "aliases.json", aliases)
    step("writing")
    written = refinement.write(source, plan, call)
    save(root / "writer.json", written)
    before, checks = writer_audit.protect(plan, source, written)
    save(root / "writer-checks.json", checks)
    save(root / "before.json", before)
    score = evaluate(plan, before, raw)
    save(root / "before-score.json", score)
    print(
        key,
        "initial",
        dict(score["records"]),
        len(score["shacl"]),
        "SHACL findings",
        flush=True,
    )
    step("messages")
    trial, review = semantic.refine(plan, before, call)
    save(root / "message-review.json", review)
    with LOCK:
        text, veto = repair.guard_messages(
            plan,
            before,
            trial,
            written_dates=True,
            protected_topics={
                r["id"]: r["text"] for r in raw if r["kind"] == "meeting"
            },
        )
    save(root / "message-guard.json", veto)
    save(root / "messages.json", text)
    step("activities")
    data = dict(
        plan=plan,
        rows=text,
        flex=coordinated.policy(plan, raw)["flexible"],
        schedule=raw,
    )
    result = fb.refine(client, key, data, None, "astra")
    save(root / "activity-review.json", result)
    final = result["after"]
    save(root / "after.json", final)
    after = evaluate(plan, final, raw)
    save(root / "after-score.json", after)
    assert score["evidence"] == after["evidence"]
    assert {r["id"] for r in before} == {r["id"] for r in final}
    print(
        key,
        "complete",
        sum(x != y for x, y in zip(before, text)),
        len(result["accepted"]),
        flush=True,
    )
    return key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    profiles = list(sample())
    assert len(profiles) == 3 and len(set(p.id for p, _, _ in profiles)) == 3
    if args.check:
        for p, plan, meta in profiles:
            assert not plan["commitments"]
            raw = planning.rule_records(p, plan, meta["seed"], coordinated=True)
            fixed, _ = draft.reconcile(plan, raw)
            rows, _ = experiment.project(fixed)
            score = evaluate(plan, rows, fixed)
            assert not score["shacl"]
            assert len(score["evidence"]["shared"]) == score["records"]["meeting"]
            assert list(semantic.contexts(plan, rows))
            for kind in ("meeting", "trip", "booking", "purchase", "message"):
                prompt = planning.pilot_instruction(kind, "2024-01")
                assert not any(
                    x in prompt
                    for x in (
                        "journey in January",
                        "Vienna commitment",
                        "review during January",
                        "fixed review",
                    )
                )
            print(meta["source_id"], plan["job"], dict(score["records"]))
        return
    client = AuditClient(fb.Meter(ROOT, args.live))
    errors = []
    with ThreadPoolExecutor(max_workers=CONFIG["workers"]) as pool:
        jobs = {
            pool.submit(compute, client, prof, m): prof[0].id + "_" + m
            for m in ["LLM", "Rule"]
            for prof in profiles
        }
        for fut in as_completed(jobs):
            try:
                fut.result()
            except Exception:
                errors.append(jobs[fut])
                traceback.print_exc()
    print(
        "failures",
        errors,
        "total including reservations",
        sum(x["usd"] for x in client.meter.entries),
    )
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
