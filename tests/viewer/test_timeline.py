import json

import yaml

from tests.viewer.conftest import ROOT

CONFIG = ROOT / "experiments/make/config/longitudinal.yaml"


def _timelines(site):
    for p in json.loads((site / "data/index.json").read_text())["personas"]:
        yield p["id"], json.loads((site / "data" / p["id"] / "timeline.json").read_text())["items"]


def test_timeline_spans_three_years(site):
    for pid, items in _timelines(site):
        assert min(i["start"] for i in items)[:10] == "2024-01-01", pid
        assert max((i["end"] or i["start"]) for i in items)[:10] <= "2026-12-31", pid


def test_transition_dates(site):
    profiles = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["profiles"]
    for (pid, items), prof in zip(_timelines(site), profiles, strict=True):
        want = sorted((str(c["date"]), c["kind"]) for c in prof["changes"])
        got = sorted((i["start"][:10], i["label"].lower().replace(" ", "_")) for i in items if "_transition_" in i["id"])
        assert got == want, pid
