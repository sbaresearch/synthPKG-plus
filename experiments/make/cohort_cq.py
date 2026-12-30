"""Exploratory coverage diagnostics. Plans establish scope. Queries use observed records only."""
import argparse
import itertools
import json
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from rdflib import Graph, Dataset, RDF, XSD, Literal, URIRef
import cohort_preference as cq12
import cq12_coverage as domains
from privpkg.generator.record_choices import load_catalog
from cohort_generate import stamp,digest
from cohort_link import sources, OBS, NG, P, S, day, DAY, overlaps
from longitudinal_run import write
from privpkg.generator.main import _write_sorted_nquads
from privpkg.offline import activate

PREFIX=f"""PREFIX p: <{P}>
PREFIX s: <{S}>
PREFIX l: <https://w3id.org/llm-persona#>
PREFIX so: <http://www.w3.org/ns/sosa/>
PREFIX xsd: <{XSD}>
"""
def previous(dt):
    return str(day(dt)-DAY)


def cases(p):
    uri = p["uri"]
    ctx = p["contexts"]
    jobs = [c for c in ctx if c["change"]!="move"]
    employed = [c for c in jobs if c["employer"]]
    if employed:
        dates = [p["start"]]+[d for c in jobs[1:] for d in [previous(c["start"]),c["start"]]]
        dates = sorted(set(dates))
        gold = []
        for dt in dates:
            c = [c for c in jobs if c["start"]<=dt][-1]
            if c["employer"]:
                gold.append([dt,uri+"_employment_"+str(c["job_number"]+1),c["employer"],c["occupation"],c["mode"]])
        values = " ".join(f'"{x}"^^xsd:date' for x in dates)
        yield 1,"Which job, employer and working arrangement applied on "+", ".join(dates)+"?", """
        SELECT DISTINCT ?date ?role ?employer ?job ?mode WHERE {
          VALUES ?date { DATES }
          @me p:hasEmploymentRole ?role . ?role s:worksFor/s:name ?employer ; s:roleName ?job ;
              p:roleWorkMode ?mode ; s:startDate ?start .
          OPTIONAL { ?role s:endDate ?end }
          FILTER(?start <= ?date && (!BOUND(?end) || ?end >= ?date)) }""".replace("DATES",values),gold
    if p["hobbies"] or p["memberships"]:
        gold = [[uri+f"_{kind}_{i}",cat,item["name"],item["start_date"],item["end_date"]]
                for field,kind,cat in [("hobbies","hobby","hobby"),("memberships","membership","club")]
                for i,item in enumerate(p[field])]
        yield 3,"Which hobbies and memberships are recorded, and when?", """
        SELECT DISTINCT ?period ?kind ?name ?start ?end WHERE {
          ?period p:owner @me ; p:kind ?kind ; s:name ?name ; s:startDate ?start .
          VALUES ?kind { "hobby" "club" } OPTIONAL { ?period s:endDate ?end } }""",gold
    if employed:
        org = employed[0]["employer"]
        yield 4,"Which meetings, communications and salary records refer to employment at "+org+"?", """
        SELECT DISTINCT ?role ?meeting ?message ?salary WHERE {
          @me p:hasEmploymentRole ?role . ?role s:worksFor ?org . ?org s:name ?name .
          FILTER(STR(?name)=ORG)
          { { ?meeting p:underRole ?role . ?message s:about ?meeting } { @me p:hasEmailThread ?message } }
          UNION { { ?salary p:period ?role } { ?salary s:sender ?org ; p:transactionCategory ?cat ; s:recipient @me }
                  FILTER(STR(?cat)="salary") } }""".replace("ORG",Literal(org).n3()),None
    yield 5,"Which places did the person visit and when? Count distinct visits by place.", """
        SELECT DISTINCT ?place ?visit ?at WHERE { @me p:hasLocationVisit ?visit .
          ?visit p:visitedPlace ?place ; s:startDate ?at . }""",None
    transition = next((c["start"] for c in jobs if c["change"] in ("job_change","retire")),None)
    if transition:
        left,right = previous(transition)[:7],transition[:7]
        yield 6,f"What income amounts and payers were recorded in {left} and {right}?", """
        SELECT DISTINCT ?paid ?record ?payer ?amount ?role WHERE {
          ?record p:incomeTransaction true ; p:period ?role ; s:sender ?payer ;
            s:recipient @me ; s:price ?amount ; s:orderDate ?paid .
          FILTER(SUBSTR(STR(?paid),1,7) IN ("LEFT","RIGHT")) }""".replace("LEFT",left).replace("RIGHT",right),None
    periods = p["periods"]
    if any(t["kind"]=="treatment" for t in periods):
        yield 7,"Which appointments belong to treatment, and which measurements fall within its dates?", """
        SELECT DISTINCT ?course ?appointment ?measurement ?when WHERE {
          ?course a p:TreatmentPeriod ; p:owner @me ; s:startDate ?from ; s:endDate ?to .
          { ?appointment p:period ?course ; p:kind "appointment" ; s:startDate ?when }
          UNION { ?measurement so:hasFeatureOfInterest @me ; so:resultTime ?when }
          FILTER(SUBSTR(STR(?when),1,10) >= STR(?from) && SUBSTR(STR(?when),1,10) <= STR(?to)) }""",None
    studies = [t for t in periods if t["kind"]=="study"]
    if p["template"]=="student":
        studies.append(dict(start=p["start"],end=p["end"]))
    if any(max(a["start"],b["start"])<=min(a["end"],b["end"]) for a,b in itertools.combinations(studies,2)):
        yield 8,"Which invitations and tutorials refer to which courses during overlapping enrolments?", """
        SELECT DISTINCT ?course ?tutorial ?invitation ?date ?other WHERE {
          { ?course a p:EducationPhase ; p:owner @me ; p:agent ?provider ; s:startDate ?first .
            ?tutorial p:duringStudy ?course ; p:kind "tutorial" ; s:startDate ?date .
            ?invitation s:about ?tutorial ; s:sender ?provider . }
          { ?other a p:EducationPhase ; p:owner @me ; s:startDate ?start }
          { ?tutorial s:attendee @me } { ?invitation s:recipient @me }
          OPTIONAL { ?other s:endDate ?end } OPTIONAL { ?course s:endDate ?last }
          FILTER(?course != ?other && ?start <= ?date && ?first <= ?date &&
              (!BOUND(?end) || ?date <= ?end) && (!BOUND(?last) || ?date <= ?last)) }""",None
    if any(c["change"] in ("move","job_change") for c in ctx) and any(
            c["template"]=="student" or (c["employer"] and c["mode"]!="remote") for c in ctx):
        yield 9,"Where did the person commute from and to before and after each move or job change?", """
        SELECT DISTINCT ?day ?home ?destination ?trip ?arrival WHERE {
          ?trip p:kind "commute"; p:atHome ?res ; s:subjectOf ?arrival; s:startDate ?day; s:location ?destination .
          ?res p:owner @me ; s:addressLocality ?home . ?arrival p:visitedPlace ?destination ; s:startDate ?when . }""",None
    if any(c["housing"]=="owned" for c in ctx) or any(t["kind"]=="vehicle" for t in periods):
        yield 10,"During which periods did the person own assets, live in a property or use a vehicle?", """
        SELECT DISTINCT ?asset ?title ?start ?end ?use ?since ?until WHERE {
          ?title a p:Ownership ; p:owner @me ; p:asset ?asset ; s:startDate ?start .
          OPTIONAL { ?title s:endDate ?end }
          OPTIONAL { { ?use a p:HousingPhase ; p:owner @me ; p:asset ?asset ; s:startDate ?since .
                         OPTIONAL { ?use s:endDate ?until } }
                     UNION { ?use p:usesVehicle ?title ; s:attendee @me ; s:startDate ?since } } }""",None
    if p["trips"]:
        yield 11,"Which trips and purposes have both reservations and payments?", """
        SELECT DISTINCT ?trip ?purpose ?booking ?payment WHERE {
          @me p:hasTrip ?trip . ?trip p:travelPurpose ?purpose .
          { ?trip p:hasBooking ?booking } UNION { ?payment p:bookingForTrip ?trip ; s:orderDate ?paid . } }""",None
    yield 12,cq12.QUESTION,cq12.QUERY,None


def supported(p,n,rows):
    if n==4:
        return all(any(row[i] for row in rows) for i in [2,3])
    if n in (6,9):
        kinds = ("job_change","retire") if n==6 else ("move","job_change")
        return all(any(row[0][:10]<c["start"] for row in rows) and any(row[0][:10]>=c["start"] for row in rows)
                   for c in p["contexts"] if c["change"] in kinds)
    if n==7:
        return all(any(r[i] for r in rows) for i in (1,2))
    if n==10:
        return bool(rows) and all(r[4] for r in rows)
    if n==11:
        expected = {(t["id"],t["purpose"]) for t in p["trips"]}
        return all({tuple(r[:2]) for r in rows if r[i]}==expected for i in (2,3))
    return bool(rows)


def audit(folder):
    activate()
    p = json.loads((folder/"plan.json").read_text())
    me = URIRef(p["uri"])
    path = folder/"history.nq"
    assert digest(path)==json.loads((folder/"receipt.json").read_text())["sha256"]
    raw = path.read_bytes()
    g = Graph().parse(data=b"\n".join(line[:-len(OBS)]+b" ." for line in raw.splitlines()
                                    if line.endswith(OBS)),format="nt")
    from cohort_views import add_view
    add_view(folder,g)
    ds = Dataset()
    ann = ds.graph(NG["benchmark_annotations"])
    summary = {}
    evidence = {}
    private = Graph().parse(data=b"\n".join(line[:-len(cq12.PRIVATE)]+b" ." for line in raw.splitlines()
                                         if line.endswith(cq12.PRIVATE)), format="nt")
    catalogue = load_catalog(folder.parent/"record_choices.yaml")
    scope = domains.eligible(me, g, private, domains.supported_targets(catalogue))
    for n,text,body,ref in cases(p):
        q = PREFIX+body.replace("@me",me.n3())
        node = URIRef(str(me)+f"_coverage_cq{n}")
        for pred,obj in [(RDF.type,P.BenchmarkQuestion),(P.forPersona,me),
                         (P.nlQuestion,Literal(text,lang="en")),(P.sparqlQuery,Literal(q,datatype=XSD.string)),
                         (P.answerType,Literal("table",datatype=XSD.string))]:
            ann.add((node,pred,obj))
        if ref is not None:
            ann.add((node,P.goldAnswer,Literal(json.dumps(ref,ensure_ascii=False),datatype=XSD.string)))
        rs=g.query(q)
        rows=sorted([[str(x) if x is not None else None for x in r] for r in rs],key=json.dumps)
        ok = (rows==sorted(ref,key=json.dumps)) if ref is not None else supported(p,n,rows)
        if n==12:
            details=cq12.score(rows,me,private)
            details["original_rows"]=len(list(g.query(PREFIX+cq12.ORIGINAL.replace("@me",me.n3()))))
            write(folder/"preference-audit.json",details)
            separate = domains.domain_results(scope, details)
            # Retain this legacy flag only in the per-person verification file,
            # whose digest must match the immutable reproduction archive.
            ok=details["confirmed"]["both"]
        summary[n] = dict(rows=len(rows),criterion_met=ok,reference=ref is not None)
        evidence[n] = dict(question=text,sparql=q,fields=list(map(str,rs.vars)),reference=ref,rows=rows)
    _write_sorted_nquads(ds,folder/"questions.nq")
    write(folder/"responses.json",evidence)
    write(folder/"coverage.json",summary)
    return p["id"], {n: row for n, row in summary.items() if n != 12}, separate


def check_shared(root,folders):
    ds=Dataset()
    ds.parse(root/"links.nq",format="nquads")
    obs,ann = ds.graph(NG["observed_pkg"]),ds.graph(NG["benchmark_annotations"])
    events=json.loads((root/"link-plan.json").read_text())["events"]
    targets={URIRef(x["event"]).n3().encode() for x in events}
    # Exact projection of the additional host-side predicates read by the CQ2 queries.
    for folder in folders:
        lines=[]
        for line in (folder/"history.nq").read_bytes().splitlines():
            if not line.endswith(OBS):
                continue
            s,p,o=line[:-len(OBS)].split(b" ",2)
            if (s in targets and p in (b"<https://schema.org/attendee>",b"<https://schema.org/startDate>")) or (
                    o in targets and p==b"<https://w3id.org/synthpkg/hasEvent>"):
                lines.append(line[:-len(OBS)]+b" .")
        if lines:
            obs.parse(data=b"\n".join(lines),format="nt")
    matches=[]
    for e in events:
        node=URIRef(e["event"]+"/attendance/"+e["guest"].split("/")[-1])
        q=ann.value(node,P.sparqlQuery)
        expected=[[e["event"],"colleague"]]
        rows=sorted([list(map(str,r)) for r in obs.query(str(q))]) if q else []
        ok=rows==expected and json.loads(str(ann.value(node,P.goldAnswer)))==expected
        matches.append(dict(event=e["event"],expected=expected,rows=rows,match=ok))
    write(root/"shared-checks.json",matches)
    return dict(expected=len(events),exact=sum(x["match"] for x in matches))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("--workers",type=int,required=True)
    args = parser.parse_args()
    activate()
    started,tic = stamp(),time.perf_counter()
    _,folders=sources(args.out)
    totals={str(n):Counter() for n in range(1,12) if n!=2}
    cq12_cases = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for name,results,parts in pool.map(audit,folders):
            cq12_cases[name] = parts
            print(name, " ".join(str(n)+("+" if row["criterion_met"] else "-") for n,row in results.items()),flush=True)
            for n,row in results.items():
                totals[str(n)].update(dict(eligible=1,nonempty=int(row["rows"]>0),criterion_met=int(row["criterion_met"])))
    rates = domains.totals(cq12_cases)
    totals.update(rates)
    write(args.out/"cq12-by-domain.json",dict(people=len(cq12_cases),coverage=rates,cases=cq12_cases))
    print("CQ12", rates, flush=True)
    shared=check_shared(args.out,folders)
    write(args.out/"coverage-run.json",dict(started_utc=started,finished_utc=stamp(),workers=args.workers,
          wall_s=time.perf_counter()-tic,individual=totals,shared_events=shared))
if __name__=="__main__":
    main()
