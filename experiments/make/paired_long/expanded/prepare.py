"""Replay only original planning responses. All downstream model calls use a separate ledger."""

import hashlib
import json
import os
import shutil
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parents[4]
ROOT = Path(os.environ.get("LONG_BATCH_DIR", BASE / "runs/replay"))
OLD = Path(os.environ.get("LONG_REFERENCE", BASE / "runs/long-paired-v2"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run():
    assert ROOT.resolve() != OLD.resolve()
    cfg = BASE / "experiments/make/config/longitudinal.yaml"
    for i, sp in enumerate(yaml.safe_load(cfg.read_text())["profiles"], 1):
        person = f"long{i:02d}"
        src = OLD / person
        env = json.loads((src / "environment.json").read_text())
        assert env["config_hash"] == sha(cfg)
        dst = ROOT / person
        dest = dst / "provider/responses"
        dest.mkdir(exist_ok=True, parents=True)
        keys = set()
        for step in ["planning", "recurrence"]:
            for f in (src / "calls" / step).glob("*/requests.jsonl"):
                k = json.loads(f.read_text().splitlines()[-1])["key"]
                keys.add(k)
                shutil.copyfile(
                    src / "provider/responses" / f"{k}.json", dest / f"{k}.json"
                )
        ledger = [
            x
            for x in json.loads((src / "provider/spending.json").read_text())
            if x["key"] in keys
        ]
        assert len(ledger) == len(keys)
        meta = {
            "profile": sp,
            "persona_seed": env["seed"],
            "plan_cost_if_uncached": sum(x["usd"] for x in ledger),
            "cached_calls": len(keys),
            "old_graphs": {
                a: {
                    f: sha(src / a / person / f)
                    for f in (
                        "before.nq",
                        "after.nq",
                        "history.nq",
                        "first_only.nq",
                        "unchanged.nq",
                    )
                }
                for a in ("Rule", "LLM")
            },
        }
        (dst / "baseline.json").write_text(json.dumps(meta, indent=2, default=str))
        print(person, sp["profile"], sp["seed"], env["seed"], len(keys))


if __name__ == "__main__":
    run()
