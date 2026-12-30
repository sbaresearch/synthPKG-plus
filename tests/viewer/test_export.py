import json
import re

from tests.viewer.conftest import ROOT


def test_six_people_in_order(site):
    index = json.loads((site / "data/index.json").read_text())
    assert index["order"] == [p["id"] for p in index["personas"]]
    assert [p["id"].split("_", 1)[0] for p in index["personas"]] == ["AT", "DE", "FR", "AT", "DE", "FR"]
    assert len(index["personas"]) == 6
    for p in index["personas"]:
        d = site / "data" / p["id"]
        for name in ("card.json", "stats.json", "timeline.json", "exposure.json", "graph.json", "profile-observed.json"):
            assert (d / name).is_file(), (p["id"], name)
        assert (d / index["portraits"][p["id"]]).is_file()


def test_portraits_are_web_size(site):
    for f in (ROOT / "assets/portraits").glob("*.jpg"):
        assert f.stat().st_size < 120_000
    assert len(list((ROOT / "assets/portraits").glob("long0[1-6].jpg"))) == 6
    assert not list((ROOT / "assets").rglob("*.png"))


def test_total_size(site):
    assert sum(f.stat().st_size for f in site.rglob("*") if f.is_file()) < 100 * 1024 * 1024


def test_relative_urls_for_github_pages(site):
    html = (site / "index.html").read_text()
    assert not re.search(r"""(?:src|href)=["']/(?!/)""", html)
    for js in (site / "static").glob("*.js"):
        assert not re.search(r"""fetch\(\s*["'`]/""", js.read_text()), js.name
