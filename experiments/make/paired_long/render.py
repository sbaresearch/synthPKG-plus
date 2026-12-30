"""Use the identical offline domain projections with an alternative agenda."""

import copy

import yaml

import longitudinal_audit
import longitudinal_run
import longitudinal_summary
from paired_long.base import CASE, CFG, DATA, ID, ROOT, read, save


def run():
    data = copy.deepcopy(DATA)
    data["settings"]["calendar"].update(
        proposal_max_shift_minutes=CFG["max_shift_minutes"],
        proposal_last_hour=CFG["work_max_hour"],
    )
    plans = read(ROOT / "plans.json")
    env = read(ROOT / "environment.json")
    assert set(plans) == {p["start"] for p in env["contexts"]}
    root = ROOT / "LLM"
    root.mkdir(exist_ok=True, parents=True)
    (root / "longitudinal.yaml").write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    )
    longitudinal_run.generate((root, CASE, data), calendars=plans)
    longitudinal_audit.one(root / ID)
    save(root / "summary.json", longitudinal_summary.summary(root))


if __name__ == "__main__":
    run()
