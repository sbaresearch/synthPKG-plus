"""Explore the same six development histories with a different refiner and external judge.
The default is offline replay. Baselines and previous outputs are read only.
"""

import argparse
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import behavioural_pilot as pilot
from behavioural_focus import focus
from journal import behavioural_choices as bc
from journal import behavioural_refinement as br
from journal import measure
from journal.common import read, save, table

ASTRA = "gpt-6.3-astra"
OPUS = "claude-opus-5-6"
RATES = {ASTRA: (8, 40), OPUS: (4, 20)}
CAP = 6.0
STUDY = Path(__file__).resolve().parent
CASES = pilot.HISTORIES


def cost(model, usage):
    i, o = RATES[model]
    return (
        i
        * (
            usage["input_tokens"]
            + usage.get("cache_read_input_tokens", 0)
            + usage.get("cache_creation_input_tokens", 0)
        )
        + o * usage["output_tokens"]
    ) / 1e6


class Meter:
    def __init__(self, root, live):
        self.root = root
        self.live = live
        self.lock = threading.Lock()
        self.pending = {}
        self.charges = (
            read(root / "usage.json") if (root / "usage.json").exists() else []
        )

    def start(self, key, model, body, maximum):
        with self.lock:
            estimate = cost(
                model, dict(input_tokens=len(body) + 2000, output_tokens=maximum)
            )
            if (
                sum(c["usd"] for c in self.charges)
                + sum(self.pending.values())
                + estimate
                > CAP
            ):
                raise RuntimeError("Pilot cost allowance reached")
            self.pending[key] = estimate

    def finish(self, key, model, usage, elapsed):
        with self.lock:
            self.pending.pop(key)
            self.charges.append(
                dict(
                    key=key,
                    model=model,
                    usage=usage,
                    seconds=elapsed,
                    usd=cost(model, usage),
                )
            )
            save(self.root / "usage.json", self.charges)


class Client:
    def __init__(self, meter):
        self.meter = meter
        self.guard = threading.Lock()
        self.locks = {}

    def call(self, request):
        import hashlib

        model = request["model"]
        is_claude = model == OPUS
        body = json.dumps(
            request, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
        key = hashlib.sha256(body).hexdigest()
        target = self.meter.root / "responses" / (key + ".json")
        with self.guard:
            lock = self.locks.setdefault(key, threading.Lock())
        with lock:
            if target.exists():
                entry = read(target)
                if entry["key"] != key or entry["model"] != model:
                    raise ValueError("Cache mismatch")
                return entry["answer"]
            if not self.meter.live:
                raise RuntimeError("Offline replay missing " + key)
            limit = request["max_tokens" if is_claude else "max_output_tokens"]
            if is_claude:
                url = "https://api.anthropic.com/v1/messages"
                headers = {
                    "x-api-key": os.environ["ANTHROPIC_API_KEY"],
                    "anthropic-version": "2023-06-01",
                }
            else:
                url = "https://api.openai.com/v1/responses"
                headers = {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}
            headers["Content-Type"] = "application/json"
            req = urllib.request.Request(url, headers=headers, data=body)
            self.meter.start(key, model, body, limit)
            for n in range(4):
                if n and hasattr(self.meter, "retry"):
                    self.meter.retry(key, model, body, limit)
                t = time.monotonic()
                try:
                    with urllib.request.urlopen(req, timeout=240) as r:
                        obj = json.load(r)
                    break
                except urllib.error.HTTPError as ex:
                    if ex.code in (429, 500, 502, 503, 504, 529) and n < 3:
                        time.sleep(
                            min(35, int(ex.headers.get("retry-after") or 4 * (2**n)))
                        )
                        continue
                    err = json.loads(ex.read()).get("error", {})
                    raise RuntimeError(
                        f"{model} HTTP {ex.code} {err.get('type')} {err.get('param')} "
                        + (str(err.get("message"))[:180] if ex.code == 400 else "")
                    ) from None
            elapsed = time.monotonic() - t
            usage = {
                k: v
                for k, v in obj["usage"].items()
                if k
                in (
                    "input_tokens",
                    "output_tokens",
                    "cache_read_input_tokens",
                    "cache_creation_input_tokens",
                )
            }
            self.meter.finish(key, model, usage, elapsed)
            if not re.fullmatch(
                re.escape(model) + r"(?:-\d{4}-?\d\d-?\d\d)?", obj["model"]
            ):
                raise ValueError("Unexpected provider model " + obj["model"])
            if is_claude:
                if obj.get("stop_reason") != "end_turn":
                    raise ValueError(str(obj.get("stop_reason")))
                raw = "".join(p["text"] for p in obj["content"] if p["type"] == "text")
            else:
                if obj.get("status") != "completed":
                    raise ValueError(str(obj.get("incomplete_details")))
                raw = "".join(
                    p["text"]
                    for o in obj["output"]
                    for p in o.get("content", [])
                    if p["type"] == "output_text"
                )
            ans = json.loads(raw)
            save(
                target,
                dict(
                    key=key,
                    model=model,
                    resolved_model=obj["model"],
                    usage=usage,
                    seconds=elapsed,
                    answer=ans,
                ),
            )
            return ans

    def judge(self, stage, prompt, data):
        request = dict(
            model=OPUS,
            max_tokens=2600,
            system=prompt,
            messages=[
                dict(
                    role="user",
                    content=json.dumps(
                        data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    ),
                )
            ],
            output_config=dict(
                effort="medium",
                format=dict(type="json_schema", schema=pilot.FORMATS["judge"]),
            ),
        )
        answer = self.call(request)
        if answer.get("preference") not in {
            "A",
            "B",
            "equal",
            "uncertain",
        } or not answer.get("reason"):
            raise ValueError("Incomplete judgment")
        return answer

    def refine(self, stage, prompt, data):
        builder = pilot.Calls(self.meter.root)
        builder.choices = True
        request = builder.request(stage, prompt, data)
        request["model"] = ASTRA
        return self.call(request)


def inputs(source, key):
    return [read(source / key / x) for x in pilot.INPUTS]


def verify(source, prior, out):
    expected = read(STUDY / "results/behavioural-pilot/checksums.json")
    old = read(prior / "design.json")
    if pilot.digest(prior / "design.json") != expected["choices/design.json"]:
        raise ValueError("Expected the archived choices pilot")
    if old["prompts"] != [bc.REVIEW, bc.CHOOSE, bc.CHECK, pilot.JUDGE_PROMPT]:
        raise ValueError("Changed prompts")
    for h in CASES:
        for x in pilot.INPUTS:
            if pilot.digest(source / h / x) != old["input_sha256"][h][x]:
                raise ValueError("Changed source " + h)
        for x in [
            "after/records.json",
            "decisions.json",
            "changes.json",
            "before/scores.json",
            "after/scores.json",
        ]:
            if pilot.digest(prior / h / x) != expected["choices/" + h + "/" + x]:
                raise ValueError("Changed mini run " + h)
    design = dict(
        source=old["input_sha256"],
        histories=CASES,
        previous=old["critic"],
        new=ASTRA,
        judge=OPUS,
        prices_usd_million=RATES,
        refinement_effort="low",
        judging_effort="medium",
        prompts=old["prompts"],
        rounds=2,
        scope="Exploratory paired pilot on the same inspected histories, no added faults.",
        whole="Compare each edited quarter against baseline and compare both outputs directly. Equal inputs are unchanged. Score a preference only when both orders agree.",
        local="Show each changed group with all other baseline activities as context. One decision per group. Include identical controls for each history and each group.",
        caching="One inference per distinct request. Identical inputs across methods reuse the same result.",
    )
    design = json.loads(json.dumps(design))
    if (out / "design.json").exists() and read(out / "design.json") != design:
        raise ValueError("Design changed")
    save(out / "design.json", design)


def run_astra(key, source, root, client):
    p, sch, flex, before = inputs(source, key)
    start = time.monotonic()
    stage = bc.Choices(client.refine, p, flex, sch)
    after, log, b, a = br.run(p, before, flex, sch, stage)
    dst = root / "astra" / key
    save(dst / "after/records.json", after)
    save(dst / "changes.json", pilot.changes(before, after))
    save(dst / "decisions.json", log)
    save(dst / "delta.json", measure.delta(b, a))
    for label, rows, score in (("before", before, b), ("after", after, a)):
        save(dst / label / "scores.json", score)
        graph = measure.graph(p, rows)
        graph.serialize(destination=dst / label / "dataset.nq", format="nquads")
    if not (dst / "elapsed.json").exists():
        save(dst / "elapsed.json", dict(seconds=time.monotonic() - start))
    print(
        "Astra",
        key,
        "retained",
        sum(e["accepted"] for t in log for e in t["decisions"]),
        "edits",
        flush=True,
    )


def grade(key, which, source, prior, root, client):
    p, _, _, before = inputs(source, key)
    folder = prior / key if which == "mini" else root / "astra" / key
    after = read(folder / "after/records.json")
    log = read(folder / "decisions.json")
    control = client.judge("same", pilot.JUDGE_PROMPT, pilot.pair(p, before, before))

    def compare(a, b):
        if a == b:
            return dict(outcome="unchanged")
        return pilot.judge(client.judge, pilot.pair(p, a, b), "whole")

    result = dict(history=compare(before, after), control=control, local=[])
    if which == "astra":
        result["mini_to_astra"] = compare(
            read(prior / key / "after/records.json"), after
        )
    for d in (d for t in log for d in t["decisions"] if d["accepted"]):
        ex = focus(p, before, after, d["ids"])
        if ex["A"] == ex["B"]:
            raise ValueError("Invisible edit")
        verdict = pilot.judge(client.judge, ex, "local")
        identical = client.judge("same", pilot.JUDGE_PROMPT, dict(ex, B=ex["A"]))
        result["local"].append(
            dict(
                events=d["ids"], field=d["edit"]["field"], control=identical, **verdict
            )
        )
    save(root / "judgments" / which / (key + ".json"), result)
    print(
        "Opus",
        which,
        key,
        result["history"]["outcome"],
        "focus",
        [e["outcome"] for e in result["local"]],
        "control",
        control["preference"],
        flush=True,
    )


def report(source, prior, root):
    summaries = []
    changes = []
    for h in CASES:
        p, _, _, before = inputs(source, h)
        for label, run in [("mini", prior), ("astra", root / "astra")]:
            folder = run / h
            b, a = [read(folder / n / "scores.json") for n in ("before", "after")]
            delta = read(folder / "delta.json")
            records = read(folder / "changes.json")
            verdicts = read(root / "judgments" / label / (h + ".json"))
            counts = Counter(r["kind"] for r in records)
            summaries.append(
                dict(
                    history=h,
                    refiner=label,
                    meetings=b["records"]["meeting"],
                    edit_groups=len(verdicts["local"]),
                    meetings_changed=counts["meeting"],
                    messages_changed=counts["message"],
                    visits_changed=counts["visit"],
                    flags_before=sum(x == "flag" for x in b["ledger"].values()),
                    flags_after=sum(x == "flag" for x in a["ledger"].values()),
                    shacl_before=len(b["shacl"]),
                    shacl_after=len(a["shacl"]),
                    same_evidence=b["evidence"] == a["evidence"],
                    lost=len(delta["lost"]),
                    new_flags=len(delta["new_flags"]) + len(delta["new_conflicts"]),
                    claude=verdicts["history"]["outcome"],
                    vs_mini=verdicts.get("mini_to_astra", {}).get("outcome", ""),
                    identical=verdicts["control"]["preference"],
                )
            )
            for g in verdicts["local"]:
                for eid in g["events"]:
                    diff = next(r for r in records if r["id"] == eid)

                    def desc(row):
                        return " / ".join(
                            [
                                row["start"],
                                row["place"],
                                *p["contacts"].get(row.get("contact"), []),
                            ]
                        )

                    changes.append(
                        dict(
                            history=h,
                            refiner=label,
                            group=" ".join(g["events"]),
                            event=eid,
                            title=diff["before"]["text"],
                            before=desc(diff["before"]),
                            after=desc(diff["after"]),
                            first=g["responses"][0]["normalised"],
                            reverse=g["responses"][1]["normalised"],
                            preference=g["outcome"],
                            identical=g["control"]["preference"],
                        )
                    )
    table(root / "summary.csv", summaries)
    table(root / "events.csv", changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("prior", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument(
        "--stage", choices=["verify", "mini", "astra", "judge", "all"], default="all"
    )
    args = parser.parse_args()
    source, prior, out = args.source, args.prior, args.out
    if any(
        out.resolve().is_relative_to(d.resolve())
        or d.resolve().is_relative_to(out.resolve())
        for d in [source, prior]
    ):
        raise ValueError("Keep archived data separate")
    verify(source, prior, out)
    if args.stage == "verify":
        return
    client = Client(Meter(out, args.live))

    def blinded(which):
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda h: grade(h, which, source, prior, out, client), CASES))

    if args.stage in ("mini", "all"):
        blinded("mini")
    if args.stage in ("astra", "all"):
        for h in CASES:
            run_astra(h, source, out, client)
    if args.stage in ("judge", "all"):
        blinded("astra")
        report(source, prior, out)
    print(
        "API calls charged",
        len(client.meter.charges),
        "estimated USD",
        round(sum(x["usd"] for x in client.meter.charges), 4),
    )


if __name__ == "__main__":
    main()
