"""CQ12. Retrieve visible evidence, then separately verify attribution against withheld facts."""
from collections import defaultdict
from rdflib import Graph, URIRef
from privpkg.namespaces import PRIVPKG as P, NAMED_GRAPHS as NG

QUESTION = ("Which entertainment interests and food choices are reflected in activities and purchases? "
            "List the evidence for each topic separately.")
# One row per record, not all combinations of an event and a purchase. No use of
# motivations, private diet labels, annotations or a particular merchant.
QUERY = """
SELECT DISTINCT ?domain ?topic ?label ?kind ?record ?detail ?preference WHERE {
  { { @me l:hasInterest ?preference . ?preference l:preferenceTarget ?topic .
      BIND("entertainment" AS ?domain) }
    UNION
    { ?topic <http://www.w3.org/2004/02/skos/core#inScheme> <https://w3id.org/synthpkg/scheme/food> .
      BIND("food" AS ?domain) } }
  { ?topic <http://www.w3.org/2004/02/skos/core#prefLabel> ?label }
  { { ?record s:about ?topic . BIND("event" AS ?kind)
      FILTER (EXISTS { @me p:hasEvent ?record } && EXISTS { ?record s:attendee @me }) }
    UNION { { ?record s:category ?topic } { @me p:hasLocationVisit ?record } BIND("visit" AS ?kind) }
    UNION { { ?record s:category ?topic } { @me p:hasOnlineOrder ?record } BIND("order" AS ?kind) }
    UNION { { ?record s:category ?topic } { @me p:hasTransaction ?record } BIND("transaction" AS ?kind) } }
  { ?record s:description ?detail }
}"""

# Run the original question on both releases too, for a two-by-two comparison.
ORIGINAL = """
SELECT DISTINCT ?pref ?topic ?activity ?purchase WHERE {
  { @me l:hasInterest ?pref . ?pref l:preferenceTarget ?topic }
  { ?activity s:about ?topic } { ?activity s:attendee @me }
  { ?purchase s:about ?activity } { @me p:hasTransaction ?purchase } }"""

PRIVATE = b" <"+str(NG["private_truth"]).encode()+b"> ."
HIDDEN = {P.motivatedBy.n3().encode(), P.hasDietaryPreference.n3().encode()}


def truth(raw):
    lines=[line[:-len(PRIVATE)]+b" ." for line in raw.splitlines() if
           line.endswith(PRIVATE) and line.split(b" ",2)[1] in HIDDEN]
    return Graph().parse(data=b"\n".join(lines),format="nt")


def score(rows, me, private):
    """Report observable support and the subset confirmed by the private generation trace."""
    diet = set(private.objects(me,P.hasDietaryPreference))
    observed, confirmed = defaultdict(set), defaultdict(set)
    examples = defaultdict(dict)
    for domain,topic,label,kind,record,detail,pref in rows:
        key=(domain,topic)
        observed[key].add(kind)
        sources=set(private.objects(URIRef(record),P.motivatedBy))
        valid=(URIRef(pref) in sources if domain=="entertainment" and pref else
               domain=="food" and bool(sources & diet))
        if valid:
            confirmed[key].add(kind)
            examples[key].setdefault(kind,dict(id=record,description=detail,topic=label))
    def flags(groups,domain):
        entries=[kinds for (scope,_),kinds in groups.items() if scope==domain]
        return dict(activity=any(bool(x & {"event","visit"}) for x in entries),
            purchase=any(bool(x & {"order","transaction"}) for x in entries),
            paired=any(bool(x & {"event","visit"}) and bool(x & {"order","transaction"}) for x in entries),
            calendar_pair=any("event" in x and bool(x & {"order","transaction"}) for x in entries),
            online_pair=any(bool(x & {"event","visit"}) and "order" in x for x in entries),
            card_pair=any(bool(x & {"event","visit"}) and "transaction" in x for x in entries))
    result={}
    for name,groups in (("visible",observed),("confirmed",confirmed)):
        r={d:flags(groups,d) for d in ("food","entertainment")}
        r["both"]=r["food"]["paired"] and r["entertainment"]["paired"]
        r["either"]=r["food"]["paired"] or r["entertainment"]["paired"]
        result[name]=r
    result["examples"]=[dict(domain=d,topic=t,records=v) for (d,t),v in sorted(examples.items())
        if set(v)&{"event","visit"} and set(v)&{"transaction","order"}]
    return result
