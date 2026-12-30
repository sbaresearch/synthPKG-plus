"""Static Pages build of the persona viewer: ``python -m viewer.export --collection <dir> --out <dir>``.

Every response the viewer would give for a persona is drawn from the real app (in-process TestClient) and written as
JSON under ``<out>/data``; the front end (``index.html`` + ``static/``) is copied beside it. The layout is read by
``viewer/static/api.js`` in static mode: ``data/index.json``, ``data/<pid>/{card,stats,timeline,exposure,graph}.json``,
``data/<pid>/portrait.png`` and ``data/<pid>/<view>-<key>.json`` (key = ``staticKey``: SOURCES order joined with "+").
"""
from __future__ import annotations

import argparse
import itertools
import json
import shutil
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from viewer.app import STATIC_DIR, create_app, index_html
from viewer.graph import SOURCES
from viewer.pkg6x4 import SPAN
from viewer.run import load_persona, open_run
from viewer.static_graph import export_graph

VIEWS = ("profile", "policy", "map", "sensors", "rhythm", "finance", "social")
SUBSETS = [[s for s in SOURCES if s in c] for n in range(1, len(SOURCES) + 1) for c in itertools.combinations(SOURCES, n)]


def _dump(value) -> bytes:
    return json.dumps(value, sort_keys=True, indent=None, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _get(client: TestClient, url: str):
    r = client.get(url)
    if r.status_code != 200:
        raise RuntimeError(f"GET {url} -> {r.status_code} {r.text}")
    return r


def _timeline(client: TestClient, pid: str, span: tuple[str, str] | None) -> dict:
    if span is None:
        return _get(client, f"/timeline?persona={pid}").json()
    first, last = span
    items = _get(client, f"/timeline?persona={pid}&from={first}&to={last}").json()["items"]
    for it in items:
        if it["start"][:10] < first:
            it["start"] = first
        if it["end"] and it["end"][:10] > last:
            it["end"] = last
    return {"items": items}


def export(collection: Path, out: Path, personas: list[str] | None = None, span: tuple[str, str] | None = None) -> dict:
    """Write the static build of ``collection`` to ``out`` (replacing ``out`` itself, nothing around it).

    ``personas`` (optional) fixes the order the static viewer lists them in: it must name every persona of the
    collection exactly once. It is written as ``order`` in index.json; without it the viewer sorts as usual.
    ``span`` (first day, last day) keeps the timeline to that window: items outside it are dropped and bars are cut at its ends."""
    collection, out = Path(collection).resolve(), Path(out).resolve()
    if out == collection or out in collection.parents:
        raise ValueError(f"--out {out} would overwrite the collection {collection}")
    client = TestClient(create_app(None))
    r = client.post("/run", json={"path": str(collection)})
    if r.status_code != 200:
        raise RuntimeError(f"cannot open {collection}: {r.status_code} {r.text}")
    pids = r.json()["personas"]
    if personas is not None:
        unknown, missing = sorted(set(personas) - set(pids)), sorted(set(pids) - set(personas))
        if unknown or missing or len(set(personas)) != len(personas):
            raise ValueError(f"--personas must list every persona of the collection exactly once (unknown: {unknown}, omitted: {missing}, duplicates: {len(personas) != len(set(personas))})")
        pids = list(personas)
    run = open_run(collection)

    files: dict[str, bytes] = {}
    infos, warnings, statuses, portraits = [], {}, [], {}
    for pid in pids:
        r = client.post(f"/run/persona/{pid}")
        if r.status_code != 200:
            raise RuntimeError(f"cannot load persona {pid}: {r.status_code} {r.text}")
        warnings[pid] = r.json()["warnings"]
        infos += _get(client, "/personas").json()
        statuses.append(_get(client, "/status").json())
        base = f"data/{pid}/"
        card = _get(client, f"/persona/{pid}/card").json()
        portrait = client.get(f"/portrait/{pid}")
        if portrait.status_code == 200:
            name = "portrait.jpg" if portrait.headers["content-type"] == "image/jpeg" else "portrait.png"
            files[base + name] = portrait.content
            portraits[pid] = name   # index.json tells the static front end which file holds each portrait
        elif portrait.status_code != 404:
            raise RuntimeError(f"GET /portrait/{pid} -> {portrait.status_code}")
        files[base + "card.json"] = _dump(card)
        files[base + "stats.json"] = _dump(_get(client, f"/stats?personas={pid}&depth=1").json())
        files[base + "timeline.json"] = _dump(_timeline(client, pid, span))
        files[base + "exposure.json"] = _dump(_get(client, f"/exposure?persona={pid}").json())
        for view in VIEWS:
            for subset in SUBSETS:
                url = f"/{view}?persona={pid}&sources={','.join(subset)}"
                body = _get(client, url).json()
                if view == "map":   # the map never reads a visit's own id; dropping it keeps the 6000 visits per person small
                    for visit in body["visits"]:
                        visit.pop("id", None)
                files[f"{base}{view}-{'+'.join(subset)}.json"] = _dump(body)
        files[base + "graph.json"] = _dump(export_graph(load_persona(run, pid), pid))
    if any(s != statuses[0] for s in statuses):
        raise RuntimeError("personas disagree on /status; the static build has one status")
    index = {"personas": infos, "status": statuses[0], "warnings": warnings}
    if any(n != "portrait.png" for n in portraits.values()):
        index["portraits"] = portraits
    if personas is not None:
        index["order"] = pids
    files["data/index.json"] = _dump(index)

    if out.exists():
        if any(out.iterdir()) and not (out / "data/index.json").is_file():
            raise ValueError(f"--out {out} is not empty and is not a previous export (no data/index.json); refusing to delete it")
        shutil.rmtree(out)
    for rel, data in files.items():
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    shutil.copytree(STATIC_DIR, out / "static", ignore=shutil.ignore_patterns("index.html", "__pycache__"))
    (out / "index.html").write_text(index_html(), encoding="utf-8")   # its "static/..." refs resolve against out/
    written = [p for p in out.rglob("*") if p.is_file()]
    return {"personas": len(pids), "files": len(written), "bytes": sum(p.stat().st_size for p in written)}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m viewer.export", description=__doc__.splitlines()[0])
    ap.add_argument("--dataset", type=Path, help="PKG-6x4 folder (e.g. data/PKG-6x4): build its collection, then export it")
    ap.add_argument("--portraits", type=Path, default=Path("assets/portraits"), help="web-size <id>.jpg portraits for --dataset")
    ap.add_argument("--collection", type=Path, help="collection or run folder, e.g. out/pkg6x4 (see viewer.pkg6x4)")
    ap.add_argument("--out", required=True, type=Path, help="folder to (re)write, e.g. docs/viewer")
    ap.add_argument("--personas", type=lambda v: [x.strip() for x in v.split(",") if x.strip()],
                    help="comma-separated persona ids: the order the static viewer lists them in (must name all of them)")
    args = ap.parse_args(argv)
    if args.dataset:
        from viewer.pkg6x4 import build_collection, people_ids
        with tempfile.TemporaryDirectory() as tmp:
            groups = build_collection(args.dataset, Path(tmp), args.portraits)
            s = export(Path(tmp), args.out, groups, SPAN)
        print(f"{s['personas']} personas ({', '.join(people_ids(args.dataset))}), {s['files']} files, {s['bytes'] / 1e6:.1f} MB -> {args.out}")
        return
    if not args.collection:
        ap.error("give --dataset (PKG-6x4) or --collection")
    s = export(args.collection, args.out, args.personas)
    print(f"{s['personas']} personas, {s['files']} files, {s['bytes'] / 1e6:.1f} MB -> {args.out}")


if __name__ == "__main__":
    main()
