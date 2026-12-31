"""Domain hooks: a domain's own plan, and what it adds to the backbone without changing it.

A domain may define two hooks in its projection module. Both are called with keywords::

    def build_plan(persona, life_plan, rng):
        # the domain's own plan, e.g. the plants a persona grows
        return (LeisurePeriod("Tomatoes", start),)

    def contribute_places(persona, life_plan, own_plan, rng):
        return [contributed_place(persona, "gardening", "allotment", "Allotment garden", "allotment")]

The state builder calls them after everything else, each with a random stream of its own,
and stores the results in ``Backbone.domain_plans`` and ``Backbone.contributed_places``,
kept apart from the core plans and the place registry. ``own_plan(backbone, name)`` and
``contributed(backbone, name)`` read them back.

Four conditions make a contribution safe; the first two are checked here, when the
backbone is built, and the last two by tests and ``synthpkg domains check``:

1. Namespaced. Every key starts with ``<domain>_`` and every IRI with
   ``<persona>_<domain>_``, so a contribution cannot reuse a core place or another
   domain's.
2. Added, not changed. Contributions are built after the core registry and stored apart
   from it; the registry and its order are what they were without the domain.
3. Own randomness. The hook draws only from the ``rng`` it is given, a stream of its own,
   so other draws do not move.
4. Nothing depends on it. Only the contributing domain reads its contribution; a core
   domain that declares ``contributed_places`` fails ``domains check``. Switching the
   domain off therefore leaves every other domain's output byte-identical.
"""
from __future__ import annotations

import importlib
import random

from privpkg.generator.iri import iri_slug
from privpkg.generator.places import PlaceRef
from privpkg.namespaces import DATA

#: The backbone parts a domain may contribute to. Places only, for now.
CONTRIBUTABLE = ("places",)


class ContributionError(ValueError):
    """A contribution that would change or collide with what is already there."""


def contributed_place(persona, domain: str, suffix: str, name: str, place_type: str,
                      **attrs) -> PlaceRef:
    """A place owned by ``domain``, with a key and IRI in that domain's namespace."""
    slug = iri_slug(suffix)
    return PlaceRef(f"{domain}_{slug}", DATA[f"{persona.id}_{domain}_place_{slug}"], name,
                    place_type, **attrs)


def _hook(domain: str, name: str):
    module = importlib.import_module(f"privpkg.projections.{domain}")
    return getattr(module, name, None)


def place_hook(domain: str):
    """The domain's ``contribute_places`` function, or None."""
    return _hook(domain, "contribute_places")


def collect_plans(persona, life_plan, domains) -> tuple:
    """((domain, plan), ...) for every domain with a ``build_plan`` hook."""
    out = []
    for domain in domains:
        hook = _hook(domain, "build_plan")
        if hook is not None:
            rng = random.Random(f"{persona.seed}:plan:{domain}")
            out.append((domain, tuple(hook(persona=persona, life_plan=life_plan, rng=rng))))
    return tuple(out)


def collect_places(persona, life_plan, core_places, domains, plans=()) -> tuple:
    """((domain, places), ...) for every domain with a hook, checked against conditions 1 and 2."""
    taken_keys = {p.key for p in core_places}
    taken_iris = {p.iri for p in core_places}
    own = dict(plans)
    out = []
    for domain in domains:
        hook = place_hook(domain)
        if hook is None:
            continue
        rng = random.Random(f"{persona.seed}:contribute:{domain}:places")
        refs = tuple(hook(persona=persona, life_plan=life_plan, own_plan=own.get(domain, ()),
                          rng=rng))
        iri_prefix = str(DATA[f"{persona.id}_{domain}_"])
        for ref in refs:
            if not ref.key.startswith(f"{domain}_") or not str(ref.iri).startswith(iri_prefix):
                raise ContributionError(
                    f"{domain} contributes place {ref.key!r} outside its namespace; "
                    f"use contributed_place()")
            if ref.key in taken_keys or ref.iri in taken_iris:
                raise ContributionError(f"{domain} contributes place {ref.key!r} twice, "
                                        f"or one that already exists")
            taken_keys.add(ref.key)
            taken_iris.add(ref.iri)
        if refs:
            out.append((domain, refs))
    return tuple(out)


def own_plan(backbone, domain: str) -> tuple:
    """The plan ``domain`` built for itself through its ``build_plan`` hook."""
    return dict(backbone.domain_plans).get(domain, ())


def contributed(backbone, domain: str) -> tuple:
    """The places ``domain`` contributed, in the order its hook returned them."""
    return dict(backbone.contributed_places).get(domain, ())
