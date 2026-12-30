import json
import re
from pathlib import Path

from privpkg.domains import DOMAIN_NAMES
from viewer import pkg6x4


def test_status_lists_all_registry_domains(site):
    labels = json.loads((site / "data/index.json").read_text())["status"]["labels"]
    assert len(DOMAIN_NAMES) == 17
    assert set(DOMAIN_NAMES) <= set(labels)


def test_every_domain_has_a_colour(site):
    js = (site / "static/graph.js").read_text()
    colours = dict(re.findall(r"(\w+):\s*\"(#[0-9a-fA-F]{6})\"", js.split("export const COLORS")[1].split("};")[0]))
    assert set(DOMAIN_NAMES) <= set(colours)
    assert len({colours[d] for d in DOMAIN_NAMES}) == 17


def test_every_domain_is_used_by_someone(site):
    seen = set()
    for p in json.loads((site / "data/index.json").read_text())["personas"]:
        seen |= {it["domain"] for it in json.loads((site / "data" / p["id"] / "timeline.json").read_text())["items"]}
    assert {"work", "housing", "asset_ownership", "retirement", "hobbies", "clubs", "education"} <= seen


def test_no_hard_coded_domain_list():
    """No Python literal in the viewer names three or more registry domains (the list comes from privpkg.domains)."""
    for src in Path(pkg6x4.__file__).parent.glob("*.py"):
        for lit in re.findall(r"""(["'])((?:(?!\1).)*)\1""", src.read_text()):
            assert len(set(re.findall(r"[a-z_]+", lit[1])) & set(DOMAIN_NAMES)) < 3, f"{src.name}: {lit[1][:80]}"


def test_manifest_lists_all_17_domains(site):
    status = json.loads((site / "data/index.json").read_text())["status"]
    assert status["registry"] == list(DOMAIN_NAMES) and len(status["registry"]) == 17
    for p in json.loads((site / "data/index.json").read_text())["personas"]:
        stats = json.loads((site / "data" / p["id"] / "stats.json").read_text())
        assert stats["registry"] == list(DOMAIN_NAMES)
        profile = json.loads((site / "data" / p["id"] / "profile-observed+private+background.json").read_text())
        assert set(DOMAIN_NAMES) <= {h["domain"] for h in profile["hubs"]}


def test_no_hard_coded_v1_domain_list_in_js(site):
    """The domain list reaches the front end through the export (status.registry / labels), never as a literal array."""
    base = DOMAIN_NAMES[:10]
    for js in list((site / "static").glob("*.js")) + [site / "index.html"]:
        for arr in re.findall(r"\[[^\[\]]*\]", js.read_text()):
            assert len(set(re.findall(r"""["']([a-z_]+)["']""", arr)) & set(base)) < 3, f"{js.name}: {arr[:80]}"


def test_map_has_placed_visits(site):
    for p in json.loads((site / "data/index.json").read_text())["personas"]:
        m = json.loads((site / "data" / p["id"] / "map-observed+private+background.json").read_text())
        assert m["places"] and m["visits"] and not m["unplaced"], p["id"]
