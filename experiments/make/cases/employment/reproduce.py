"""One fictional owner's controlled three-year history, with independent checks."""
from datetime import date
from pathlib import Path
import json
from rdflib import Graph, Namespace, Literal as L, RDF, XSD
from pyshacl import validate

if not __debug__:
    raise RuntimeError("Run without -O so the case checks execute.")
HERE = Path(__file__).resolve().parent
D = Namespace("https://example.org/history/")
C = Namespace("https://example.org/case-profile/")
S = Namespace("https://schema.org/")
P = Namespace("https://w3id.org/synthpkg/")
A = Namespace("https://w3id.org/llm-persona#")
F = Namespace("http://xmlns.com/foaf/0.1/")
T = Namespace("http://rdfs.org/sioc/ns#")
SH = Namespace("http://www.w3.org/ns/shacl#")
def dt(s):return L(date.fromisoformat(s))
def string(s):return L(s,datatype=XSD.string)
def add(g,node,pairs):
    for p,o in pairs:g.add((node,p,o))
def span(g,node,kind,start,end):
    add(g,node,[(RDF.type,kind),(S.startDate,dt(start)),(S.endDate,dt(end))])
def build():
    g=Graph()
    for prefix,v in [('d',D),('case',C),('schema',S),('sp',P),('llmp',A),('foaf',F),('sioc',T)]:g.bind(prefix,v)
    for p,v in [(D.owner,"Mara Kern"),(D.ines,"Ines"),(D.tom,"Tom")]:
        add(g,p,[(RDF.type,F.Person),(F.name,L(v))])
        if p!=D.owner:g.add((D.owner,S.knows,p))
    for role,org,begin,stop in [(D.role0,D.Nordlicht,"2023-01-01","2024-06-30"),(D.role1,D.Feldweg,"2024-07-01","2025-12-31")]:
        g.add((D.owner,P.hasEmploymentRole,role))
        add(g,org,[(RDF.type,S.Organization),(S.name,L(str(org)[len(D):],lang='en'))])
        span(g,role,S.EmployeeRole,begin,stop)
        add(g,role,[(S.employee,D.owner),(S.worksFor,org)])
    for home,city,begin,stop in [(D.home1,"Linz","2023-01-01","2025-02-28"),(D.home2,"Wels","2025-03-01","2025-12-31")]:
        g.add((D.owner,A.hasResidenceEvent,home))
        span(g,home,P.HousingPhase,begin,stop)
        add(g,home,[(S.addressLocality,L(city,lang='en')),(P.housingTenure,string("rental"))])
    # Intersect local timelines without fragmenting the ongoing role when the person relocates.
    periods=[]
    for role in g.objects(D.owner,P.hasEmploymentRole):
        for home in g.objects(D.owner,A.hasResidenceEvent):
            start=max(g.value(v,S.startDate).toPython() for v in [role,home])
            end=min(g.value(v,S.endDate).toPython() for v in [role,home])
            if start<=end:periods.append((start,end,role,home))
    last=None
    for i,(start,end,role,home) in enumerate(sorted(periods),1):
        phase=D[f'phase{i}']
        kind='initial' if not last else 'post_job_change' if role!=last else 'post_relocation'
        g.add((D.owner,A.hasLifeEvent,phase))
        span(g,phase,P.LifePhase,str(start),str(end))
        add(g,phase,[(P.phaseOrdinal,L(i)),(P.phaseType,string(kind))])
        if role!=last:g.add((role,P.introducedIn,phase))
        last=role
    span(g,D.colleague,P.PersonalRelationship,"2023-01-01","2024-06-30")
    g.add((D.owner,P.hasPersonalRelationship,D.colleague))
    add(g,D.colleague,[(P.relPerson,D.owner),(P.relContact,D.ines),(P.relationshipType,string('colleague')),(P.introducedIn,D.phase1)])
    def meeting(event,thread,when,sent,sender,title,subject,category):
        g.add((D.owner,P.hasEvent,event))
        add(g,event,[(RDF.type,S.Event),(S.startDate,dt(when)),(S.attendee,D.owner),(S.attendee,sender),(S.name,L(title))])
        add(g,thread,[(RDF.type,T.Thread),(S.about,event),(S.sender,sender),(S.recipient,D.owner),(S.dateCreated,dt(sent)),(S.name,L(subject)),(P.emailCategory,string(category))])
    for m in range(36):
        ym=f'{2023+m//12}-{m%12+1:02d}'
        k=ym.replace('-','')
        event,thread,pay=D['event'+k],D['thread'+k],D['salary'+k]
        role,org,sender,amount=(D.role0,D.Nordlicht,D.ines,3000) if m<18 else (D.role1,D.Feldweg,D.tom,3300)
        g.add((D.owner,P.hasTransaction,pay))
        add(g,pay,[(RDF.type,P.Transaction),(S.sender,org),(S.recipient,D.owner),(S.price,L(f"{amount}.0",datatype=XSD.decimal)),
                   (S.priceCurrency,L("EUR")),(S.orderDate,dt(ym+'-25')),(P.transactionCategory,string('salary')),(P.incomeTransaction,L(True))])
        meeting(event,thread,ym+'-12',ym+'-08',sender,'Internal team review','Nordlicht | Internal team review','work')
        add(g,event,[(S.organizer,org),(C.underRole,role)])
    meeting(D.lunch,D.personal,"2024-07-23","2024-07-18",D.ines,"Lunch with Ines","Lunch after the Nordlicht project","personal")
    return g

def copy(g):
    h=Graph()
    for p,v in g.namespaces():h.bind(p,v)
    h+=g
    return h
def revise(g,method):
    h=copy(g)
    skipped=[]
    for thread in g.subjects(P.emailCategory,string("work")):
        event=g.value(thread,S.about)
        org=g.value(event,S.organizer)
        if method=="global":
            latest=max(g.objects(D.owner,P.hasEmploymentRole),key=lambda r:g.value(r,S.startDate))
            org=g.value(latest,S.worksFor)
        elif method=="dated":
            role=g.value(event,C.underRole)
            if (D.owner,P.hasEmploymentRole,role) not in g or org!=g.value(role,S.worksFor) or not g.value(role,S.startDate)<=g.value(event,S.startDate)<=g.value(role,S.endDate):
                skipped.append(short(thread))
                continue
        else:assert method=="organiser"
        h.set((thread,S.name,L(str(g.value(org,S.name))+" | Internal team review")))
    return h,skipped
def short(v):
    assert v is not None
    return str(v).removeprefix(str(D))
def run(g,key):
    return sorted('|'.join(map(short,row)) for row in g.query((HERE/'queries'/(key+'.rq')).read_text()))
def flags(g):
    ok,report,_=validate(g,shacl_graph=Graph().parse(HERE/'profile.ttl'),inference="none",advanced=False)
    found=sorted(short(x) for x in report.objects(None,SH.focusNode))
    assert ok==(not found)
    return found
def main():
    key=json.loads((HERE/'expected.json').read_text())
    raw=build()
    dated,skipped=revise(raw,"dated")
    assert not skipped
    variants={"original":raw,"global":revise(raw,"global")[0],"dated":dated}
    outcome={}
    for policy,g in variants.items():
        path=HERE/(policy+'.ttl')
        g.serialize(path,format='turtle')
        g=Graph().parse(path)
        assert set(g)==set(variants[policy])
        rows={q:run(g,q) for q in key}
        assert all(rows[q]==sorted(key[q]) for q in key if q!='C5' or policy=='dated')
        mismatches=[];joint=0
        # Independently enumerate the intended 36 meeting identifiers and evidence rows.
        for year in range(2023,2026):
            for month in range(1,13):
                k=f'{year}{month:02d}'
                org,sender,role,amount=('Nordlicht',D.ines,'role0',3000) if k<'202407' else ('Feldweg',D.tom,'role1',3300)
                event,thread,pay=D['event'+k],D['thread'+k],D['salary'+k]
                assert g.value(event,S.organizer)==g.value(pay,S.sender)==D[org] and g.value(pay,S.price).toPython()==amount
                assert g.value(event,S.startDate).toPython()==date(year,month,12)
                assert g.value(thread,S.about)==event and g.value(thread,S.sender)==sender
                joint+=1
                if str(g.value(thread,S.name))!=org+" | Internal team review":
                    mismatches.append(f'event{k}|thread{k}|{role}|{org}')
        assert rows['C5']==sorted(mismatches)
        before=sum(x[:11]<'event202407' for x in mismatches)
        errors=[before,len(mismatches)-before]
        assert errors=={'original':[0,18],'global':[18,0],'dated':[0,0]}[policy]
        out=flags(g)
        assert out==[]
        outcome[policy]=dict(answers=rows,subject_errors_before_after=errors,correct_sender_thread_pairs=joint,profile_flags=out)
    phase_dates=sorted((str(dated.value(p,S.startDate)),str(dated.value(p,S.endDate))) for p in dated.objects(D.owner,A.hasLifeEvent))
    assert phase_dates==[tuple(x.split('|')[:2]) for x in key['C2']]
    # Negative controls for the new role link and an existing organiser link.
    for field,value in [(S.organizer,D.Feldweg),(C.underRole,D.role1),(C.underRole,None)]:
        damaged=copy(raw)
        damaged.remove((D.event202406,field,None))
        if value is not None:damaged.add((D.event202406,field,value))
        assert flags(damaged)==['event202406']
        if field==S.organizer:
            guarded,abstained=revise(damaged,'dated')
            assert abstained==['thread202406']
            assert len(run(revise(damaged,'organiser')[0],'C5'))==1
            assert not run(guarded,'C5') and flags(guarded)==['event202406']
    outcome['controls']={'each_isolated_fault_flagged_at':'event202406','faults':['wrong organiser','wrong role','missing role'],
                          'wrong_organiser_subject_errors':{'copy_organiser':1,'guarded':0},'abstained':'thread202406','remaining_organiser_error':True}
    (HERE/'results.json').write_text(json.dumps(outcome,indent=2)+'\n')
    print('Three scenarios of the same 36 months. All checks passed.')
    print('Date-aware case matches all six keys. Latest-only and original labels each fail on 18 records.')
    print('Three isolated June faults detected. No subject errors were labelled as role-link errors.')
if __name__=="__main__":main()
