"""``synthpkg domains new`` and ``synthpkg domains remove``: add or remove an optional domain.

A domain is registered in about ten places that nothing ties together (see
privpkg/domain_tool.py). ``new`` writes all of them for an optional period domain that
builds its own plan from ``timeline.<name>_plans``; ``remove`` takes them out again. Both
show the changes first (``--dry-run`` stops there) and run ``synthpkg domains check``
afterwards. Removing a domain right after adding it gives back the files byte for byte.

What ``new`` writes:

- ``privpkg/domains.py``: the registry entry, and the domain in ``OPTIONAL_DOMAINS``
- ``privpkg/projections/<name>.py``: READS, CONFIG_KEY, COVERAGE, build_plan, project
- ``ontology/synthpkg.ttl``: the period class
- ``ontology/shapes-timeline.ttl``: the class and its period kind in the period shape
- ``privpkg/generator/longitudinal.py``: the domain in the SHARED group
- ``privpkg/config/generation.yaml``: ``timeline.<name>_plans`` with an example option
- ``queries/domains/<name>.yaml``: two competency questions
- ``ontology/DOMAINS.md``: a table row and the counts
- the hard-coded domain counts (domain_tool.COUNT_RULES) and the coverage counts that
  ``tests/test_make_domains.py`` and ``ontology/DOMAINS.md`` pin

Only optional domains are added or removed: a domain of the everyday-life core has
dependants, so removing one is a design change, not a registry edit.

Run without a name, ``new`` asks its questions one by one (``ask``); ``--answers FILE`` reads
the same answers from YAML, as written by ``--save-answers`` or by the "Add a domain" page.
The first questions are about effects on other domains: if any effect must be consistent
with a core domain, the domain cannot be optional, and ``new`` explains what would have to
change instead of writing anything.
"""
from __future__ import annotations

import ast
import difflib
import json
import keyword
import os
import re
import subprocess
import sys
from pathlib import Path

from privpkg import domain_tool as dt

#: The profiles of privpkg/domain_check.py and their rows in DOMAINS.md.
PROFILE_ROWS = {"student": "Student", "parent_caregiver": "Parent providing care",
                "retiree": "Retiree"}
RESERVED_KINDS = {"job", "treatment"}
ISOLATION_TEST = "tests/test_projection_isolation.py"

#: Effects a new domain can have on the everyday-life core: (question, backbone field the
#: core would have to read, what that field is). The readers are taken from the READS lists.
EFFECTS = {
    "money": ("Does it cost or earn money regularly (pet food, a plot rent, fees)?",
              "budget", "the monthly budget"),
    "time": ("Does it take dated time other events must avoid (appointments, weekly sessions)?",
             "blocked_ranges", "the blocked date ranges"),
    "places": ("Does the person go somewhere because of it (a garden centre, a dog park)?",
               "places", "the place registry"),
    "people": ("Does it bring new contacts (a vet, a coach, club friends)?",
               "contacts registry", "the contacts registry"),
    "health": ("Does it change health or activity (walking a dog, an allergy)?",
               "health profile", "the health profile and the event dates built from it"),
}
#: Answers to an effect question.
EFFECT_ANSWERS = ("none", "inside", "core")
#: Backbone readers of the effects not held in a single backbone field.
_NON_FIELD_READERS = {"contacts registry": ("core", "health", "contacts", "calendar", "communication",
                                            "lifestyle", "family_care"),
                      "health profile": ("health", "sensors", "commute")}

MODULE = '''"""@LABEL@: dated periods from a fictional plan (``timeline.@NAME@_plans``), one per item.

Written by ``synthpkg domains new``. An optional domain: it builds its own plan, reads
nothing else from the backbone, and nothing reads it, so ``synthpkg generate --without
@NAME@`` leaves every other domain unchanged. Describe the scope here. To add a place,
see tests/toy_domain.py; the hooks are described in privpkg/contributions.py.
@EFFECTS_DOC@"""
from privpkg.contributions import own_plan
from privpkg.generator.phases import LeisurePeriod, plan_start
from privpkg.namespaces import PRIVPKG as SP
from .periods import graphs, period


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('domain_plans',)
#: The generation.yaml timeline key holding this domain's options.
CONFIG_KEY = "@NAME@_plans"
#: The option each domain_check profile uses, so the coverage counts do not depend on a draw.
COVERAGE = {"@PROFILE@": {"items": @COVERAGE_ITEMS@}}
@EFFECTS_CONST@

def build_plan(persona, life_plan, rng):
    """The items of one option from ``timeline.@NAME@_plans``, from the start of the window."""
    options = persona.generation_config.timeline.get(CONFIG_KEY, ())
    option = rng.choice(options) if options else {}
    start = plan_start(persona)
    return tuple(LeisurePeriod(item, start) for item in option.get("items", ()))


def project(state, kb):
    out = graphs()
    for i, item in enumerate(own_plan(state.backbone, "@NAME@")):
        period(out.@GRAPH@, state.persona, f"@NAME@_{i}", SP.@CLASS@, "@KIND@",
               item.start_date, item.end_date, item.name)
    return out
'''

QUESTIONS = '''# Domain competency questions for @NAME@: what the @NAME@ domain must be able to answer.
# Written by synthpkg domains new. Replace or extend them with the questions the domain is
# meant to answer.
#
# Each question has a SPARQL query over the persona's observed graph (the private graph if
# the file says graph: private). ?owner is bound to the persona. Standard prefixes
# (synthpkg:, schema:, rdf:, rdfs:, xsd:, llmp:) are added. "expect" says what a correct
# answer is, checked against the generator state:
#   rows:   the result rows must equal the items of a backbone path, column by column
#   count:  the single result value must equal the number of items of a backbone path
#   on:     with rows, only the items active on that date (YYYY-MM-DD)
# A path may step into a domain's own plan or contributions by name, e.g.
# domain_plans.@NAME@ or contributed_places.@NAME@. `synthpkg domains check @NAME@ --run`
# runs them on offline personas.
domain: @NAME@
@GRAPH_LINE@questions:
  - id: @NAME@-1
    question: Which @LOWER@ periods does the person have, and since when?
    query: |
      SELECT ?name ?start WHERE {
        ?p a synthpkg:@CLASS@ ; synthpkg:owner ?owner ;
           schema:name ?name ; schema:startDate ?start .
      }
    expect:
      rows: domain_plans.@NAME@
      columns: {name: name, start: start_date}

  - id: @NAME@-2
    question: How many @LOWER@ periods does the person have?
    query: |
      SELECT (COUNT(?p) AS ?n) WHERE {
        ?p a synthpkg:@CLASS@ ; synthpkg:owner ?owner .
      }
    expect:
      count: domain_plans.@NAME@
@PLANNED@'''

CLASS_BLOCK = '''
synthpkg:@CLASS@ a owl:Class ;
    rdfs:label "@CLASS_LABEL@"@en ;
    rdfs:subClassOf synthpkg:Period ;
    rdfs:comment "A period of @LOWER@ (added by synthpkg domains new)."@en ;
    .
'''

SHAPE_LINE = ('\n        [ sh:class synthpkg:@CLASS@ ; sh:property [ sh:path synthpkg:kind ; '
              'sh:hasValue "@KIND@" ] ]')

YAML_BLOCK = '''  # @LABEL@ (@NAME@ domain, synthpkg domains new): fictional options, no prevalence claim.
  @NAME@_plans:
@OPTIONS@'''


class WizardError(Exception):
    """The request cannot be carried out; nothing was changed."""


class Changes:
    """Pending file edits under ``root``, applied together."""

    def __init__(self, root: Path):
        self.root = root
        self.new: dict[str, str | None] = {}

    def read(self, rel: str) -> str:
        if rel in self.new:
            return self.new[rel] or ""
        path = self.root / rel
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def write(self, rel: str, text: str) -> None:
        self.new[rel] = text

    def delete(self, rel: str) -> None:
        self.new[rel] = None

    def sub(self, rel: str, pattern: str, repl, *, count: int = 1, flags: int = 0,
            what: str = "") -> None:
        text, n = re.subn(pattern, repl, self.read(rel), count=count, flags=flags)
        if n == 0:
            raise WizardError(f"{rel}: could not find {what or pattern}")
        self.write(rel, text)

    def summary(self) -> list[str]:
        lines = []
        for rel, text in self.new.items():
            path = self.root / rel
            before = path.read_text(encoding="utf-8") if path.exists() else None
            if text is None:
                lines.append(f"  delete   {rel}")
            elif before is None:
                lines.append(f"  create   {rel} ({text.count(chr(10))} lines)")
            elif before != text:
                diff = list(difflib.unified_diff(before.splitlines(), text.splitlines(), lineterm="", n=0))
                plus = sum(1 for d in diff if d.startswith("+") and not d.startswith("+++"))
                minus = sum(1 for d in diff if d.startswith("-") and not d.startswith("---"))
                lines.append(f"  change   {rel} (+{plus} -{minus})")
        return lines

    def apply(self) -> None:
        for rel, text in self.new.items():
            path = self.root / rel
            if text is None:
                if path.exists():
                    path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")


# ── Registry parsing ─────────────────────────────────────────────────────────

def _additional(changes: Changes) -> dict[str, str]:
    src = changes.read("privpkg/domains.py")
    block = re.search(r"ADDITIONAL_DOMAINS = MappingProxyType\(\{(.*?)\n\}\)", src, re.S)
    if not block:
        raise WizardError("privpkg/domains.py: ADDITIONAL_DOMAINS not found")
    return dict(re.findall(r'"(\w+)"\s*:\s*"(\w+)"', block.group(1)))


def _tuple(changes: Changes, rel: str, name: str) -> list[str]:
    m = re.search(rf"^{name} = \(([^)]*)\)", changes.read(rel), re.M)
    return re.findall(r'"(\w+)"', m.group(1)) if m else []


def _module_constants(src: str) -> dict:
    out = {}
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return out


def _class_of_kind(changes: Changes, kind: str) -> str | None:
    m = re.search(r'\[ sh:class synthpkg:(\w+) ; sh:property \[ sh:path synthpkg:kind ; '
                  rf'sh:hasValue "{re.escape(kind)}" \]', changes.read("ontology/shapes-timeline.ttl"))
    return m.group(1) if m else None


# ── Counts ───────────────────────────────────────────────────────────────────

def _shift_counts(changes: Changes, delta: int, rules) -> None:
    words = dt.COUNT_WORDS
    numbers = {w: k for k, w in words.items()}

    def shifted(m):
        v = m.group(1)
        if v.isdigit():
            new = str(int(v) + delta)
        elif v in numbers and numbers[v] + delta in words:
            new = words[numbers[v] + delta]
        else:
            raise WizardError(f"cannot shift the count {v!r}")
        return m.group(0)[:m.start(1) - m.start(0)] + new + m.group(0)[m.end(1) - m.start(0):]

    for rel, pattern in rules:
        changes.sub(rel, pattern, shifted, count=0, what=f"the count ({pattern})")


def _shift_profile(changes: Changes, profile: str, delta: int) -> None:
    def bump(m):
        return f"{m.group(1)}{int(m.group(2)) + delta}{m.group(3)}"
    changes.sub("tests/test_make_domains.py", rf'(active_counts"\] == \{{[^}}]*"{profile}": )(\d+)()',
                bump, what=f"the {profile} coverage count")
    row = re.escape(PROFILE_ROWS[profile])
    changes.sub("ontology/DOMAINS.md", rf"(^\| {row} \|[^\n]*\| *)(\d+)( \|$)", bump, flags=re.M,
                what=f"the {PROFILE_ROWS[profile]} row of the coverage table")


# ── new ──────────────────────────────────────────────────────────────────────

def plan_new(name: str, *, kind: str | None = None, cls: str | None = None,
             label: str | None = None, profile: str = "student",
             options=None, none_option: bool = True, planned=(), graph: str = "observed",
             effects=None, root: Path = dt.ROOT) -> Changes:
    """The edits that add the optional domain ``name``.

    ``options`` lists the plan options, each a list of item names (default: one example);
    ``none_option`` adds an option without items; ``planned`` holds questions the domain should
    answer that still need a query; ``graph`` is observed or private; ``effects`` maps an
    effect of EFFECTS to a note on how the domain approximates it inside itself.
    """
    changes = Changes(root)
    kind = kind or name
    words = name.split("_")
    cls = cls or "".join(w.capitalize() for w in words) + "Period"
    label = label or " ".join(words).capitalize()
    lower = label[0].lower() + label[1:]
    class_label = re.sub(r"(?<!^)(?=[A-Z])", " ", cls)

    if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or keyword.iskeyword(name):
        raise WizardError(f"{name!r} is not a valid module name (lower case, digits, _)")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", kind):
        raise WizardError(f"period kind {kind!r} must be lower case")
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", cls):
        raise WizardError(f"class name {cls!r} must be CamelCase")
    if profile not in PROFILE_ROWS:
        raise WizardError(f"profile must be one of {', '.join(PROFILE_ROWS)}")
    additional = _additional(changes)
    base = _tuple(changes, "privpkg/domains.py", "BASE_DOMAINS")
    if name in additional or name in base or name == "core":
        raise WizardError(f"{name} is already a domain")
    if (root / "privpkg" / "projections" / f"{name}.py").exists():
        raise WizardError(f"privpkg/projections/{name}.py already exists")
    if kind in additional.values() or kind in RESERVED_KINDS:
        raise WizardError(f"period kind {kind!r} is taken")
    if re.search(rf"^synthpkg:{cls}\b", changes.read("ontology/synthpkg.ttl"), re.M):
        raise WizardError(f"synthpkg:{cls} already exists in ontology/synthpkg.ttl")
    if re.search(rf"^  {name}_plans:", changes.read("privpkg/config/generation.yaml"), re.M):
        raise WizardError(f"timeline.{name}_plans already exists in generation.yaml")
    if any(c in label for c in '"\\`\n'):
        raise WizardError("the label may not contain quotes, backslashes, backticks or line breaks")
    if graph not in ("observed", "private"):
        raise WizardError("graph must be observed or private")
    options = [list(o) for o in (options or [[f"Example {lower}"]])]
    options = [[str(i).strip() for i in o if str(i).strip()] for o in options]
    options = [o for o in options if o]
    if not options:
        raise WizardError("at least one option needs an item")
    effects = {k: str(v).strip() for k, v in (effects or {}).items()}
    unknown = sorted(set(effects) - set(EFFECTS))
    if unknown:
        raise WizardError(f"unknown effects: {', '.join(unknown)}")
    planned = [str(q).strip() for q in planned if str(q).strip()]

    def flow(items):
        return "[" + ", ".join(json.dumps(i, ensure_ascii=False) for i in items) + "]"

    option_lines = (["    - {}"] if none_option else []) + [f"    - {{items: {flow(o)}}}" for o in options]
    if effects:
        effects_doc = ("\nEffects on other domains, approximated inside this domain (the core does not\n"
                       "see them):\n\n" + "".join(f"- {k}: {v}\n" for k, v in effects.items()))
        effects_const = ("#: Effects on other domains that this domain only approximates (synthpkg domains new).\n"
                         f"EFFECTS = {json.dumps(effects, ensure_ascii=False)}\n")
    else:
        effects_doc = effects_const = ""
    planned_block = ("\n# Questions the domain should also answer; each still needs a query and an\n"
                     "# expected answer before it can move to questions (synthpkg domains check warns).\n"
                     "planned:\n" + "".join(f"  - {json.dumps(q, ensure_ascii=False)}\n" for q in planned)
                     ) if planned else ""

    def fill(text):
        for k, v in (("@EFFECTS_DOC@", effects_doc), ("@EFFECTS_CONST@", effects_const),
                     ("@COVERAGE_ITEMS@", json.dumps(options[0], ensure_ascii=False)),
                     ("@OPTIONS@", "".join(line + "\n" for line in option_lines)),
                     ("@PLANNED@", planned_block), ("@GRAPH@", graph),
                     ("@GRAPH_LINE@", "graph: private\n" if graph == "private" else ""),
                     ("@NAME@", name), ("@KIND@", kind), ("@CLASS@", cls), ("@LABEL@", label),
                     ("@LOWER@", lower), ("@PROFILE@", profile), ("@CLASS_LABEL@", class_label)):
            text = text.replace(k, v)
        return text

    changes.sub("privpkg/domains.py", r"(ADDITIONAL_DOMAINS = MappingProxyType\(\{.*?,)(\n\}\))",
                lambda m: f'{m.group(1)}\n    "{name}": "{kind}",{m.group(2)}', flags=re.S,
                what="the end of ADDITIONAL_DOMAINS")
    changes.sub("privpkg/domains.py", r'^(OPTIONAL_DOMAINS = \([^)]*")\)',
                lambda m: f'{m.group(1)}, "{name}")', flags=re.M, what="OPTIONAL_DOMAINS")
    changes.write(f"privpkg/projections/{name}.py", fill(MODULE))
    changes.write("ontology/synthpkg.ttl", changes.read("ontology/synthpkg.ttl") + fill(CLASS_BLOCK))
    changes.sub("ontology/shapes-timeline.ttl", r"(synthpkg:PeriodShape .*?)(\n    \) ;)",
                lambda m: m.group(1) + fill(SHAPE_LINE) + m.group(2), flags=re.S,
                what="the end of the period shape's class list")
    changes.sub("privpkg/generator/longitudinal.py", r'^(SHARED = \([^)]*")\)',
                lambda m: f'{m.group(1)}, "{name}")', flags=re.M, what="SHARED")
    changes.sub("privpkg/config/generation.yaml", r"^timeline:\n",
                lambda m: m.group(0) + fill(YAML_BLOCK), flags=re.M, what="timeline:")
    changes.write(f"queries/domains/{name}.yaml", fill(QUESTIONS))
    changes.sub("ontology/DOMAINS.md", r"(^\| Additional domain \|.*?\n)((?:\|[^\n]*\n)+)",
                lambda m: m.group(1) + m.group(2) +
                f"| {label} | `{name}` | Periods from a fictional plan (`timeline.{name}_plans`), "
                f"one per item. Written by `synthpkg domains new`; describe the scope here. |\n",
                flags=re.M | re.S, what="the table of additional domains")
    changes.sub(ISOLATION_TEST, r'(assert set\(PROJECTIONS\) == \{[^}]*")\}',
                lambda m: f'{m.group(1)}, "{name}"}}', what="the projection set")
    _shift_counts(changes, +1, dt.COUNT_RULES + dt.ADDITIONAL_COUNT_RULES)
    _shift_profile(changes, profile, +1)
    return changes


# ── remove ───────────────────────────────────────────────────────────────────

def plan_remove(name: str, *, root: Path = dt.ROOT) -> Changes:
    changes = Changes(root)
    additional = _additional(changes)
    if name not in additional:
        raise WizardError(f"{name} is not an additional domain"
                          + (" (the ten v1.0 domains cannot be removed)"
                             if name in _tuple(changes, "privpkg/domains.py", "BASE_DOMAINS") else ""))
    if name not in _tuple(changes, "privpkg/domains.py", "OPTIONAL_DOMAINS"):
        raise WizardError(f"{name} belongs to the everyday-life core: other domains depend on it, "
                          "so removing it is a design change, not a registry edit")
    kind = additional[name]
    module_rel = f"privpkg/projections/{name}.py"
    consts = _module_constants(changes.read(module_rel)) if changes.read(module_rel) else {}
    cls = _class_of_kind(changes, kind)

    changes.sub("privpkg/domains.py", rf'(\n    "{name}": "{kind}",| "{name}": "{kind}",|"{name}": "{kind}",\s*)',
                "", what=f"the registry entry of {name}")
    changes.sub("privpkg/domains.py", rf'(, "{name}"|"{name}", )(?=[^\n]*\)$)', "", flags=re.M,
                what=f"{name} in OPTIONAL_DOMAINS")
    changes.delete(module_rel)
    if cls:
        ttl = changes.read("ontology/synthpkg.ttl")
        ttl = re.sub(rf"\nsynthpkg:{cls} a owl:Class ;.*?\n    \.\n", "", ttl, count=1, flags=re.S)
        # Properties of the class (rdfs:domain), declared in blocks that end with "    ."
        ttl = re.sub(rf"\nsynthpkg:\w+ a owl:\w+Property ;(?:(?!\n    \.\n).)*?"
                     rf"rdfs:domain synthpkg:{cls} ;.*?\n    \.\n", "", ttl, flags=re.S)
        changes.write("ontology/synthpkg.ttl", ttl)
        shapes = changes.read("ontology/shapes-timeline.ttl")
        start = shapes.find(f"\n        [ sh:class synthpkg:{cls} ;")
        if start < 0:
            raise WizardError(f"ontology/shapes-timeline.ttl: no shape for synthpkg:{cls}")
        depth, i = 0, shapes.index("[", start)
        while True:
            depth += {"[": 1, "]": -1}.get(shapes[i], 0)
            i += 1
            if depth == 0:
                break
        changes.write("ontology/shapes-timeline.ttl", shapes[:start] + shapes[i:])
    for group in ("SHARED", "DYNAMIC"):
        if name in _tuple(changes, "privpkg/generator/longitudinal.py", group):
            changes.sub("privpkg/generator/longitudinal.py",
                        rf'^({group} = \([^)]*?)(, "{name}"|"{name}", )', lambda m: m.group(1),
                        flags=re.M, what=f"{name} in {group}")
    key = consts.get("CONFIG_KEY")
    if key:
        yaml = changes.read("privpkg/config/generation.yaml")
        lines = yaml.split("\n")
        at = next((i for i, line in enumerate(lines) if re.fullmatch(rf"  {key}:\s*", line)), None)
        if at is not None:
            end = at + 1
            while end < len(lines) and lines[end].startswith("    "):
                end += 1
            begin = at
            while begin > 0 and lines[begin - 1].startswith("  #") and name.split("_")[0] in lines[begin - 1].lower():
                begin -= 1
            changes.write("privpkg/config/generation.yaml", "\n".join(lines[:begin] + lines[end:]))
    if (root / "queries" / "domains" / f"{name}.yaml").exists():
        changes.delete(f"queries/domains/{name}.yaml")
    changes.sub("ontology/DOMAINS.md", rf"^\|[^\n]*\| `{name}` \|[^\n]*\n", "", flags=re.M,
                what=f"the DOMAINS.md row of {name}")
    changes.sub(ISOLATION_TEST, rf'(assert set\(PROJECTIONS\) == \{{[^}}]*?)(, "{name}"|"{name}", )',
                lambda m: m.group(1), what=f"{name} in the projection set")
    _shift_counts(changes, -1, dt.COUNT_RULES + dt.ADDITIONAL_COUNT_RULES)
    for profile, option in (consts.get("COVERAGE") or {}).items():
        if any(option.values()):
            _shift_profile(changes, profile, -1)
    return changes


def leftovers(name: str, root: Path, terms: list[str]) -> list[str]:
    """Tracked files that still mention the removed domain."""
    words = [t for t in terms if t]
    try:
        out = subprocess.run(["git", "grep", "-n", "-w", *sum((["-e", t] for t in words), []), "--",
                              ".", ":!docs/w3id"], cwd=root, capture_output=True, text=True).stdout
    except OSError:
        return []
    return [line for line in out.splitlines() if line.strip()]


# ── guided: answers, questions and the core-change explanation ───────────────

ANSWER_KEYS = ("name", "label", "class", "kind", "profile", "effects", "questions", "options",
               "none_option", "graph")


def readers_of(field: str) -> list[str]:
    """Domains that read ``field`` of the backbone, from their READS lists."""
    if field in _NON_FIELD_READERS:
        return list(_NON_FIELD_READERS[field])
    from privpkg.domains import declared_reads
    return sorted(d for d, reads in declared_reads().items() if field in reads)


def core_change(effects: dict) -> str:
    """Why a domain with effects marked "core" cannot be optional, and what would change."""
    lines = ["This domain cannot be optional: other domains would have to take it into account.",
             "Nothing was written. What a core change would involve:", ""]
    for key, answer in effects.items():
        if answer != "core":
            continue
        _, field, what = EFFECTS[key]
        lines.append(f"- {key}: {what} would have to include it, and its readers would change: "
                     f"{', '.join(readers_of(field))}.")
    lines += ["",
              "Either change the core on a branch (a new part of the backbone, built before its",
              "readers; the readers declare it in READS; the domain moves to CORE_DOMAINS; the",
              "output of the readers changes, so it needs a new release), or answer 'inside' and",
              "let the domain approximate the effect in its own records, with the gap recorded.",
              "See 'Adding a domain' in ontology/DOMAINS.md."]
    return "\n".join(lines)


def validate_answers(raw: dict) -> dict:
    """Answers from a file or the questions, checked and with defaults filled in."""
    if not isinstance(raw, dict):
        raise WizardError("the answers must be a mapping")
    unknown = sorted(set(raw) - set(ANSWER_KEYS))
    if unknown:
        raise WizardError(f"unknown answers: {', '.join(unknown)}")
    effects = {}
    for key, value in (raw.get("effects") or {}).items():
        if key not in EFFECTS:
            raise WizardError(f"unknown effect {key!r}; the effects are {', '.join(EFFECTS)}")
        if isinstance(value, dict):
            answer, note = value.get("answer", "none"), value.get("note", "")
        else:
            answer, note = value, ""
        if answer not in EFFECT_ANSWERS:
            raise WizardError(f"effect {key}: answer {answer!r} must be one of {', '.join(EFFECT_ANSWERS)}")
        if answer == "inside" and not str(note).strip():
            raise WizardError(f"effect {key}: an 'inside' answer needs a note saying what the core does not see")
        effects[key] = {"answer": answer, "note": str(note).strip()}
    for key in EFFECTS:
        effects.setdefault(key, {"answer": "none", "note": ""})
    if not raw.get("name") and not any(e["answer"] == "core" for e in effects.values()):
        raise WizardError("the answers need a name")
    options = raw.get("options") or []
    if not isinstance(options, list) or not all(isinstance(o, list) for o in options):
        raise WizardError("options must be a list of lists of item names")
    return {"name": str(raw.get("name") or "").strip(), "label": raw.get("label"), "class": raw.get("class"),
            "kind": raw.get("kind"), "profile": raw.get("profile") or "student", "effects": effects,
            "questions": [str(q) for q in raw.get("questions") or []], "options": options,
            "none_option": bool(raw.get("none_option", True)), "graph": raw.get("graph") or "observed"}


def load_answers(path: str) -> dict:
    import yaml
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise WizardError(f"cannot read {path}: {exc}")
    return validate_answers(raw)


def dump_answers(answers: dict) -> str:
    import yaml
    out = {k: answers[k] for k in ANSWER_KEYS if answers.get(k) not in (None, [], "")}
    out["effects"] = {k: (e["answer"] if not e["note"] else e) for k, e in answers["effects"].items()
                      if e["answer"] != "none"}
    if not out["effects"]:
        del out["effects"]
    return yaml.safe_dump(out, sort_keys=False, allow_unicode=True)


def plan_from_answers(answers: dict, root: Path = dt.ROOT) -> Changes:
    effects = answers["effects"]
    if any(e["answer"] == "core" for e in effects.values()):
        raise CoreChange(core_change({k: e["answer"] for k, e in effects.items()}))
    return plan_new(answers["name"], kind=answers["kind"], cls=answers["class"], label=answers["label"],
                    profile=answers["profile"], options=answers["options"] or None,
                    none_option=answers["none_option"], planned=answers["questions"],
                    graph=answers["graph"],
                    effects={k: e["note"] for k, e in effects.items() if e["answer"] == "inside"},
                    root=root)


class CoreChange(WizardError):
    """The answers describe a domain the core would have to take into account."""


def ask(read=input, write=print) -> dict:
    """The answers, asked one by one. ``read`` and ``write`` are replaceable for tests."""
    def prompt(text, default=None, check=None):
        while True:
            got = read(f"{text}{f' [{default}]' if default else ''}: ").strip() or (default or "")
            problem = check(got) if check else None
            if not problem:
                return got
            write(f"  {problem}")

    def listing(text):
        write(text + " One per line; an empty line ends the list.")
        items = []
        while True:
            got = read("  > ").strip()
            if not got:
                return items
            items.append(got)

    write("Add an optional domain. Ctrl-C stops without changing anything.\n")
    write("1. Effects on other domains. For each: none; inside (the domain approximates it in its")
    write("   own records, and the core does not see it); or core (it must be consistent with")
    write("   other domains, so the domain cannot be optional).")
    effects = {}
    for key, (question, _, _) in EFFECTS.items():
        answer = prompt(f"   {key}: {question} none/inside/core", "none",
                        lambda a: None if a in EFFECT_ANSWERS else "answer none, inside or core")
        note = ""
        if answer == "inside":
            note = prompt("     What will the core not see? (e.g. 'pet food is not in the budget')",
                          check=lambda a: None if a else "a short note is needed")
        effects[key] = {"answer": answer, "note": note}
    if any(e["answer"] == "core" for e in effects.values()):
        return {"name": "", "effects": effects}
    write("\n2. The domain.")
    name = prompt("   Module name (lower case, e.g. gardening)",
                  check=lambda a: None if re.fullmatch(r"[a-z][a-z0-9_]*", a) else "lower case letters, digits and _")
    words = name.split("_")
    label = prompt("   Label", " ".join(words).capitalize())
    cls = prompt("   OWL class", "".join(w.capitalize() for w in words) + "Period")
    write("\n3. Questions the domain must answer, in plain language (e.g. 'Which plants does the")
    write("   person grow, and since when?'). They are kept as planned questions; two working")
    write("   questions about the periods are written for you.")
    questions = listing("  ")
    write("\n4. What a person can have: each option is one combination of items.")
    options = []
    while True:
        got = read("  option (items separated by commas; empty line ends): ").strip()
        if not got:
            break
        options.append([i.strip() for i in got.split(",") if i.strip()])
    none_option = prompt("   Can a person have none of it? yes/no", "yes",
                         lambda a: None if a in ("yes", "no") else "answer yes or no") == "yes"
    graph = prompt("\n5. Is it private (only in the private graph)? yes/no", "no",
                   lambda a: None if a in ("yes", "no") else "answer yes or no")
    profile = prompt(f"   Test profile that has the first option ({'/'.join(PROFILE_ROWS)})", "student",
                     lambda a: None if a in PROFILE_ROWS else f"one of {', '.join(PROFILE_ROWS)}")
    return {"name": name, "label": label, "class": cls, "effects": effects, "questions": questions,
            "options": options, "none_option": none_option,
            "graph": "private" if graph == "yes" else "observed", "profile": profile}


def still_yours(answers: dict) -> list[str]:
    """What the wizard did not do, for the closing message."""
    name = answers["name"]
    out = [f"Describe the scope in privpkg/projections/{name}.py and its row in ontology/DOMAINS.md.",
           f"Check the options in generation.yaml (timeline.{name}_plans): they are fictional, with no "
           "prevalence claim."]
    if answers["questions"]:
        out.append(f"Turn the {len(answers['questions'])} planned questions in queries/domains/{name}.yaml "
                   "into queries with expected answers (the format is at the top of that file).")
    else:
        out.append(f"Add the questions the domain should answer to queries/domains/{name}.yaml.")
    out.append("Add classes and properties beyond the period, with their shapes, if the questions need them.")
    for key, e in answers["effects"].items():
        if e["answer"] == "inside":
            out.append(f"Write the {key} effect into the domain's own records ({e['note']}).")
    out.append("Privacy markings, archetype prevalence and benchmark questions are not written by the "
               "wizard; see the checklist in ontology/DOMAINS.md.")
    return out


# ── CLI ──────────────────────────────────────────────────────────────────────

def _check(name: str, root: Path, run: bool) -> int:
    sys.stdout.flush()                    # our lines first, then the child's
    env = dict(os.environ, PYTHONPATH=str(root))
    argv = [sys.executable, "-c", "import sys; from privpkg.cli import main; sys.exit(main())",
            "domains", "check", *([name] if name else []), *(["--run"] if run else [])]
    return subprocess.call(argv, cwd=root, env=env)


def main_new(args, read=input) -> int:
    guided = args.answers or not args.name
    try:
        if args.answers:
            answers = load_answers(args.answers)
        elif not args.name:
            try:
                answers = validate_answers(ask(read=read))
            except (KeyboardInterrupt, EOFError):
                print("\nStopped. Nothing was changed.")
                return 1
        else:
            answers = validate_answers({"name": args.name, "label": args.label, "class": args.cls,
                                        "kind": args.kind, "profile": args.profile})
        if args.save_answers and answers.get("name"):
            Path(args.save_answers).write_text(dump_answers(answers), encoding="utf-8")
            print(f"Answers saved to {args.save_answers}.")
        changes = plan_from_answers(answers)
    except CoreChange as exc:
        print(exc)
        return 3
    except WizardError as exc:
        print(f"Error: {exc}. Nothing was changed.")
        return 2
    name = answers["name"]
    print(f"\nAdding the optional domain {name}:")
    print("\n".join(changes.summary()))
    if args.dry_run:
        print("Dry run: nothing was changed.")
        return 0
    if guided and not args.answers and not args.yes:
        if read("Write these files? yes/no [no]: ").strip() != "yes":
            print("Nothing was changed.")
            return 1
    changes.apply()
    print("\nStill yours:")
    print("\n".join(f"- {line}" for line in still_yours(answers)))
    if args.no_check:
        return 0
    print(f"\nsynthpkg domains check {name} --run:")
    return _check(name, changes.root, run=True)


def main_remove(args) -> int:
    try:
        changes = plan_remove(args.name)
    except WizardError as exc:
        print(f"Error: {exc}. Nothing was changed.")
        return 2
    module_src = changes.root.joinpath(f"privpkg/projections/{args.name}.py").read_text(encoding="utf-8")
    consts = _module_constants(module_src)
    # Other generation.yaml keys the module reads, such as a label setting: remove can only
    # list them, because it cannot tell whether another domain uses them too.
    extra_keys = sorted(set(re.findall(r'timeline\.get\(\s*"(\w+)"', module_src)) - {consts.get("CONFIG_KEY")})
    cls = _class_of_kind(Changes(changes.root), _additional(Changes(changes.root))[args.name])
    print(f"Removing the optional domain {args.name}:")
    print("\n".join(changes.summary()))
    if args.dry_run:
        print("Dry run: nothing was changed.")
        return 0
    changes.apply()
    rest = leftovers(args.name, changes.root, [args.name, cls, consts.get("CONFIG_KEY"), *extra_keys])
    if rest:
        print(f"\nStill mentioned (tests, docs or domain-specific settings; edit by hand):")
        print("\n".join(f"  {line[:150]}" for line in rest[:40]))
        if len(rest) > 40:
            print(f"  ... and {len(rest) - 40} more")
    if args.no_check:
        return 0
    print("\nsynthpkg domains check:")
    return _check("", changes.root, run=False)


def add_parsers(sub) -> None:
    new = sub.add_parser("new", help="add an optional domain: registry, module, ontology, shape, "
                                     "configuration, questions, documentation and counts")
    new.add_argument("name", nargs="?", help="module name, e.g. gardening; leave out to be asked "
                                             "the questions one by one")
    new.add_argument("--answers", metavar="FILE", help="read the answers from a YAML file (as written "
                                                       "by --save-answers or the 'Add a domain' page)")
    new.add_argument("--save-answers", metavar="FILE", help="write the answers to a YAML file")
    new.add_argument("--yes", action="store_true", help="do not ask before writing the files")
    new.add_argument("--kind", help="period kind (default: the name)")
    new.add_argument("--class", dest="cls", help="OWL class (default: <Name>Period)")
    new.add_argument("--label", help="label for the documentation (default: from the name)")
    new.add_argument("--profile", default="student", choices=list(PROFILE_ROWS),
                     help="domain_check profile in which the example option is used")
    new.add_argument("--dry-run", action="store_true", help="show the changes, change nothing")
    new.add_argument("--no-check", action="store_true", help="skip synthpkg domains check")
    rm = sub.add_parser("remove", help="remove an optional domain from every place it is registered")
    rm.add_argument("name")
    rm.add_argument("--dry-run", action="store_true", help="show the changes, change nothing")
    rm.add_argument("--no-check", action="store_true", help="skip synthpkg domains check")
