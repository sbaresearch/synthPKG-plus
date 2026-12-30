"""Shared paths, lossless result files and measured SHACL findings."""

import csv
import json
from pathlib import Path
from rdflib import Graph, RDF
from rdflib.namespace import SH
from pyshacl import validate

HERE = Path(__file__).resolve().parents[1]
SRC = HERE.parents[1]


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text())


def table(path, rows, fields=None):
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=fields or list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def findings(graph, shapes):
    """Stable rule keys even for blank-node property shapes."""
    ok, report, text = validate(graph, shacl_graph=shapes, inference="none")
    if not isinstance(report, Graph):
        raise ValueError(text)
    result = set()
    for r in report.subjects(RDF.type, SH.ValidationResult):
        shape = report.value(r, SH.sourceShape)
        owner = next(shapes.subjects(SH.property, shape), shape)
        key = (
            report.value(r, SH.focusNode),
            owner,
            report.value(r, SH.resultPath),
            report.value(r, SH.sourceConstraintComponent),
        )
        result.add(tuple(str(x or "") for x in key))
    if not ok and not result:
        raise ValueError(text)
    return sorted(result)
