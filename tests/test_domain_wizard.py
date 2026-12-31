"""synthpkg domains new|remove, on a copy of the sources."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from privpkg import domain_tool as dt
from privpkg.domain_wizard import (CoreChange, WizardError, ask, plan_from_answers, plan_new,
                                   plan_remove, validate_answers)

SOURCES = ("privpkg", "ontology", "queries")
TESTS = ("tests/test_make_domains.py", "tests/test_projection_isolation.py")


@pytest.fixture
def copy(tmp_path):
    for d in SOURCES:
        shutil.copytree(dt.ROOT / d, tmp_path / d, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "tests").mkdir()
    for t in TESTS:
        shutil.copy(dt.ROOT / t, tmp_path / t)
    return tmp_path


def _files(root):
    return {p.relative_to(root): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def _cli(root, *argv):
    env = dict(os.environ, PYTHONPATH=str(root), SYNTHPKG_NO_DOTENV="1", SYNTHPKG_ALLOW_NO_OSM="1")
    return subprocess.run([sys.executable, "-c", "import sys; from privpkg.cli import main; sys.exit(main())",
                           *argv], cwd=root, env=env, capture_output=True, text=True)


def test_new_then_remove_gives_back_every_file(copy):
    before = _files(copy)
    plan_new("gardening", root=copy).apply()
    assert _files(copy) != before
    plan_remove("gardening", root=copy).apply()
    assert _files(copy) == before


def test_a_new_domain_passes_its_checks_and_the_domain_tests(copy):
    plan_new("gardening", label="Gardening", root=copy).apply()
    check = _cli(copy, "domains", "check", "gardening", "--run", "student")
    assert check.returncode == 0 and "0 failed, 0 warnings" in check.stdout, check.stdout + check.stderr
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:warnings", "--noconftest",
                            "-p", "no:cacheprovider", *TESTS], cwd=copy, capture_output=True, text=True,
                           env=dict(os.environ, PYTHONPATH=str(copy), SYNTHPKG_NO_DOTENV="1",
                                    SYNTHPKG_ALLOW_NO_OSM="1"))
    assert tests.returncode == 0, tests.stdout[-2000:]


def test_removing_an_added_domain_leaves_a_consistent_registry(copy):
    plan_new("gardening", root=copy).apply()
    removed = _cli(copy, "domains", "remove", "gardening")
    assert removed.returncode == 0 and " 0 failed" in removed.stdout, removed.stdout + removed.stderr
    assert not (copy / "privpkg/projections/gardening.py").exists()


@pytest.mark.parametrize("name, message", [
    ("housing", "everyday-life core"), ("calendar", "v1.0"), ("nothing", "not an additional domain")])
def test_only_optional_domains_can_be_removed(copy, name, message):
    with pytest.raises(WizardError, match=message):
        plan_remove(name, root=copy)


@pytest.mark.parametrize("name, kwargs, message", [
    ("hobbies", {}, "already a domain"), ("Gardening", {}, "valid module name"),
    ("gardening", {"kind": "hobby"}, "taken"), ("gardening", {"cls": "HobbyPeriod"}, "already exists")])
def test_a_clash_is_refused_and_nothing_changes(copy, name, kwargs, message):
    before = _files(copy)
    with pytest.raises(WizardError, match=message):
        plan_new(name, root=copy, **kwargs).apply()
    assert _files(copy) == before


GARDENING = {
    "name": "gardening", "label": "Gardening",
    "effects": {"money": {"answer": "inside", "note": "seed and plant costs are not in the budget"}},
    "questions": ["Which plants does the person grow, and since when?"],
    "options": [["Tomatoes", "Basil"], ["Roses"]],
    "graph": "private", "profile": "retiree",
}


def test_guided_answers_write_a_domain_that_passes_its_checks_and_comes_out_again(copy):
    before = _files(copy)
    plan_from_answers(validate_answers(GARDENING), root=copy).apply()
    module = (copy / "privpkg/projections/gardening.py").read_text()
    assert "out.private" in module and "seed and plant costs" in module
    assert '["Tomatoes", "Basil"]' in (copy / "privpkg/config/generation.yaml").read_text()
    cqs = (copy / "queries/domains/gardening.yaml").read_text()
    assert "graph: private" in cqs and "Which plants" in cqs
    check = _cli(copy, "domains", "check", "gardening", "--run", "retiree")
    assert check.returncode == 0 and "0 failed, 1 warnings" in check.stdout, check.stdout + check.stderr
    assert "planned questions" in check.stdout
    plan_remove("gardening", root=copy).apply()
    assert _files(copy) == before


def test_an_effect_on_the_core_writes_nothing_and_names_the_readers(copy):
    before = _files(copy)
    answers = validate_answers({"name": "gardening", "effects": {"money": "core"}})
    with pytest.raises(CoreChange, match=r"budget would have to include it.*finance.*lifestyle"):
        plan_from_answers(answers, root=copy)
    assert _files(copy) == before


@pytest.mark.parametrize("raw, message", [
    ({"name": "x", "effects": {"money": "inside"}}, "needs a note"),
    ({"name": "x", "effects": {"weather": "none"}}, "unknown effect"),
    ({"name": "x", "effects": {"money": "maybe"}}, "must be one of"),
    ({"name": "x", "colour": "red"}, "unknown answers"),
    ({"effects": {}}, "need a name")])
def test_bad_answers_are_refused(raw, message):
    with pytest.raises(WizardError, match=message):
        validate_answers(raw)


def test_the_questions_give_the_same_answers_as_a_file():
    script = iter(["inside", "seed and plant costs are not in the budget", "", "", "", "",
                   "gardening", "", "",
                   "Which plants does the person grow, and since when?", "",
                   "Tomatoes, Basil", "Roses", "", "",
                   "yes", "retiree"])
    answers = validate_answers(ask(read=lambda _: next(script), write=lambda *_: None))
    assert answers == validate_answers(dict(GARDENING, **{"class": "GardeningPeriod"}))


def test_the_questions_stop_at_a_core_effect():
    script = iter(["core", "", "", "", ""])
    answers = validate_answers(ask(read=lambda _: next(script), write=lambda *_: None))
    with pytest.raises(CoreChange):
        plan_from_answers(answers)


def test_the_cli_reads_an_answers_file_and_explains_a_core_change(copy):
    import yaml
    (copy / "a.yaml").write_text(yaml.safe_dump(GARDENING))
    dry = _cli(copy, "domains", "new", "--answers", "a.yaml", "--dry-run")
    assert dry.returncode == 0 and "create   privpkg/projections/gardening.py" in dry.stdout, dry.stdout + dry.stderr
    (copy / "b.yaml").write_text(yaml.safe_dump({"name": "gardening", "effects": {"time": "core"}}))
    core = _cli(copy, "domains", "new", "--answers", "b.yaml")
    assert core.returncode == 3 and "cannot be optional" in core.stdout and "calendar" in core.stdout
    assert not (copy / "privpkg/projections/gardening.py").exists()
