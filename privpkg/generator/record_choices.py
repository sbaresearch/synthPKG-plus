"""Generate optional programme, meal and purchase details in dated histories.

Record type and venue restrict the options. Records draw independently and never
look up a matching event, purchase or benchmark question. Only the private graph
states which choice changed because of a preference.
"""
from functools import lru_cache
from pathlib import Path
import random
import re
import yaml
from rdflib import Literal, RDF, URIRef
from rdflib.namespace import SKOS
from privpkg.generator.llmp_persona import add_topic
from privpkg.namespaces import DATA, PRIVPKG as P, SCHEMA as S

CATALOG = Path(__file__).resolve().parents[1] / "config/record_choices.yaml"


@lru_cache(maxsize=8)
def load_catalog(path=CATALOG):
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if set(cfg["detail_probability"]) != {"event","visit","transaction","order"}:
        raise ValueError("Provide observation probabilities for all four record types")
    for value in [cfg["preference_probability"], *cfg["detail_probability"].values()]:
        if type(value) not in (int,float) or not 0 <= value <= 1:
            raise ValueError("Invalid choice probability")
    allowed = {"meals","groceries"} | cfg["media"].keys()
    for key in ["events","visits","purchases"]:
        if set(cfg[key].values())-allowed:
            raise ValueError("Unknown catalogue group")
    if len({x["topic"] for x in cfg["food"]}) != len(cfg["food"]):
        raise ValueError("Duplicate food topic")
    for r in cfg["food"]:
        if not r["meal"] or not r["item"] or set(r["favoured"]) & set(r.get("exclude",[])):
            raise ValueError("Inconsistent menu entry")
    for pattern in cfg["seller_filter"].values():
        re.compile(pattern)
    return cfg


def choose(person, group, rng, cfg):
    """Use a neutral draw first. A preference can change the topic of this draw."""
    food = group in ("meals", "groceries")
    if food:
        key = "meal" if group=="meals" else "item"
        items = {x["topic"]:x[key] for x in cfg["food"]}
        allowed = [x["topic"] for x in cfg["food"] if person.dietary_preference not in x.get("exclude",[])]
        preferred = [x["topic"] for x in cfg["food"] if person.dietary_preference in x["favoured"]]
    else:
        items = cfg["media"][group]
        allowed = list(items)
        preferred = [x for x in allowed if x in person.entertainment_preferences]
    if not allowed:
        return None
    original = rng.choice(list(items))
    topic = original
    if preferred and rng.random() < cfg["preference_probability"]:
        topic = rng.choice(preferred)
    elif original not in allowed:
        topic = rng.choice(allowed)
    motive = None
    if topic != original:
        suffix = "dietary" if food else f"entertainment_{person.entertainment_preferences.index(topic)}"
        motive = DATA[f"{person.id}_{suffix}"]
    return topic, rng.choice(items[topic]), motive


def opportunities(g, me, cfg):
    for ev in g.objects(me,P.hasEvent):
        title = str(g.value(ev,S.name))
        group = cfg["events"].get(title)
        if group and (ev,S.attendee,me) in g:
            yield ev,"event",group
    for v in g.objects(me,P.hasLocationVisit):
        group = cfg["visits"].get(str(g.value(v,P.visitPurpose)))
        # A visit linked to a calendar activity must not get a second menu draw.
        if group and (v,S.about,None) not in g:
            yield v,"visit",group
    for kind,link,cat in [("order",P.hasOnlineOrder,P.orderCategory),
                          ("transaction",P.hasTransaction,P.transactionCategory)]:
        for record in g.objects(me,link):
            label = str(g.value(record,cat))
            group = cfg["purchases"].get(label)
            if not group:
                continue
            seller = g.value(record,S.seller if kind=="order" else S.name)
            pattern = cfg["seller_filter"].get(label)
            if not pattern or re.search(pattern,str(seller or "")):
                yield record,kind,group


def project(g, private, person, cfg):
    """Select the concrete content within scheduled activities and existing purchases."""
    me = DATA[person.id]
    for node,kind,group in opportunities(g,me,cfg):
        rng = random.Random(f"content|{person.seed}|{node}")
        if rng.random() >= cfg["detail_probability"][kind]:
            continue
        detail = choose(person,group,rng,cfg)
        if detail is None:
            continue
        topic, name, motive = detail
        concept = add_topic(g,topic)
        family = "food" if group in ("meals","groceries") else "entertainment"
        # Separate concept scheme IRIs for record topics. The underlying topic
        # can also be the target of an independently declared interest.
        scheme = URIRef(f"{P}scheme/{family}")
        g.add((scheme,RDF.type,SKOS.ConceptScheme))
        g.add((concept,SKOS.inScheme,scheme))
        g.add((node,S.about if kind=="event" else S.category,concept))
        if group=="music" and kind in ("order","transaction"):
            name += " recording"
        if group=="films" and kind in ("order","transaction"):
            name += " ticket"
        g.add((node,S.description,Literal(name,lang="en")))
        if motive is not None:
            private.add((node,P.motivatedBy,motive))
