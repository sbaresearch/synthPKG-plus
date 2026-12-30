"""Project the same agenda, narrative, trip and health facts into linked RDF records."""

import copy

import longitudinal_audit
import longitudinal_run
import yaml
from paired_long.base import CASE, CFG, DATA, ID, ROOT, read
from paired_long.daily import evaluate
from paired_long.full.prepare import HistoryPlan
from paired_long.view import extract


def run():
    data = copy.deepcopy(DATA)
    data["settings"]["calendar"].update(
        proposal_max_shift_minutes=CFG["max_shift_minutes"],
        proposal_last_hour=CFG["work_max_hour"],
    )
    root = ROOT / "LLM"
    root.mkdir(parents=True, exist_ok=True)
    (root / "longitudinal.yaml").write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    )
    longitudinal_run.generate(
        (root, CASE, data), calendars=read(ROOT / "plans.json"), story=HistoryPlan()
    )
    longitudinal_audit.one(root / ID)
    extract("LLM")
    for arm in ("Rule", "LLM"):
        evaluate(arm)


if __name__ == "__main__":
    run()
