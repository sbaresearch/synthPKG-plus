"""Fixed, hand-selected reading tasks. Build only from the frozen observed graph."""
from pathlib import Path
import gzip
import hashlib
import json
from rdflib import Graph, URIRef, Namespace
from rdflib.namespace import SKOS
from privpkg.namespaces import PRIVPKG as P, SCHEMA as S, NAMED_GRAPHS as NG

DATASET = Path(__file__).resolve().parents[1]/'results/pkg-100-social'
LL = Namespace('https://w3id.org/llm-persona#')
MODE = 'Cannot tell from these records'
ROOT='https://w3id.org/synthpkg/data/AT_'
GROUPS = {'academic_researcher':[1,2,8,10,11,13,14], 'healthcare_worker':[17,29],
          'student':[35,42], 'remote_employee':[67], 'tradesperson':[86]}
PEOPLE = {n:ROOT+group+f'/long{n:02d}' for group,nums in GROUPS.items() for n in nums}

def observed():
    """Only parse subjects used by the fixed excerpts. A digest pins the input."""
    src=DATASET/'PKG-100.nq.gz'
    with src.open('rb') as f:
        actual=hashlib.file_digest(f,'sha256').hexdigest()
    if actual!=json.loads((DATASET/'merge-run.json').read_text())['gzip_sha256']:
        raise ValueError('The PKG-100 dataset differs from the release.')
    suffix=b' '+NG['observed_pkg'].n3().encode()+b' .\n'
    names={f'<{person}>'.encode() for person in PEOPLE.values()}
    names.update(f'<{ROOT}{g}/{s}>'.encode() for g in GROUPS for s in (
        'org_tu_wien','org_university_of_vienna','org_lkh_graz','org_fh_joanneum','topic_classical_music_43021a'))
    ends=['employment_1','employment_2','event_rec_224_from_2024-01-01','rel_peer_long13_2024-01-01',
          'event_meeting_318_from_2024-01-01','hobby_0','membership_0','event_meeting_264_from_2024-01-01',
          'email_21_from_2024-01-01','email_36_from_2024-01-01','income_8_from_2024-01-01',
          'income_59_from_2024-01-01','income_62_from_2026-05-01','visit_5_4_from_2024-01-01',
          'place_supermarket_2_home0','extra_period2','extra_period2/appointment/2025-07-01',
          'obs_resting_hr_2025-06-30','obs_resting_hr_2025-07-01','housing_0','housing_1',
          'commute_149_from_2024-01-01_journey','agenda_2025-02-03_0_in_from_2025-02-01_journey',
          'location_workplace_job0','extra_period3','extra_period3_car','title_0','dwelling_0',
          'trip_0','trip_1','trip_0_transport','booking_hotel_1_from_2024-01-01',
          'routine_30_from_2024-01-01','order_140_from_2025-09-01','tx_103_from_2024-01-01',
          'visit_pay_long02_place_shop_aida_2025-12-21_from_2025-09-01','entertainment_0']
    for i,day in [(0,'05'),(1,'01')]:
        ends.extend(f'extra_period{i}'+end for end in ('',f'/tutorial/2024-08-{day}',f'/tutorial/2024-08-{day}/invitation'))
    ends.extend(f'visit_pay_long35_place_supermarket_2_2024-01-{day}_from_2024-01-01' for day in ('05','08','13'))
    names.update(f'<{person}_{s}>'.encode() for person in PEOPLE.values() for s in ends)
    with gzip.open(src,'rb') as f:
        data=b'\n'.join(line[:-len(suffix)]+b' .' for line in f
                        if line.endswith(suffix) and line.partition(b' ')[0] in names)
    return Graph().parse(data=data,format='nt')

def build_cases(g, reference=None):
    import random
    cases,keys=[],{}
    def person(n):return URIRef(PEOPLE[n])
    def obj(n,s):return URIRef(PEOPLE[n]+'_'+s)
    def val(n,p):
        v=g.value(n,p,any=False)
        if v is None:raise ValueError(f'Missing {p} on {n}')
        return v
    def text(n,p):return str(val(n,p))
    def date(n,p=S.startDate):return text(n,p)[:10]
    def check(n,p,v):
        if (n,p,v) not in g:raise ValueError(f'Missing {n} {p} {v}')
    def name(n):return text(n,S.name)
    def rec(label,body,*refs):
        return (label,body,[str(r) for r in refs])
    def case(i,prompt,records,options):
        assert len(set(options))==len(options)==3
        order=list(range(3))
        random.Random(9010+i).shuffle(order)
        labels=[options[j] for j in order]+[MODE]
        letter=lambda j: chr(65+j)
        q=f'Q{i}'
        cases.append(dict(id=q,question=prompt,options=labels,records=[
            dict(id=letter(j),label=r[0],text=r[1]) for j,r in enumerate(records)]))
        if reference is not None:
            ref=reference[q]
            sources={letter(j):r[2] for j,r in enumerate(records)}
            if ref['sources']!=sources or ref['options']!=labels:
                raise ValueError(f'The private reference and the frozen excerpt differ for {q}.')
            keys[q]=ref
    roles=[]
    for i in (1,2):
        role=obj(10,f'employment_{i}')
        check(person(10),P.hasEmploymentRole,role)
        employer=val(role,S.worksFor)
        span='From '+date(role) if i==2 else date(role)+' to '+date(role,S.endDate)
        roles.append(rec('Employment',f'{span} · {name(employer)} · {text(role,S.roleName)} · {text(role,P.roleWorkMode)}',role,employer))
    case(1,'What changed between 28 February and 1 March 2025?',roles,
        ['Employer only','Job title only','Employer and working arrangement'])
    rel=obj(1,'rel_peer_long13_2024-01-01')
    check(rel,P.relContact,person(13));check(person(1),P.hasPersonalRelationship,rel)
    ev=obj(1,'event_rec_224_from_2024-01-01')
    ev2=obj(1,'event_meeting_318_from_2024-01-01')
    def calendar(who,event):
        check(person(who),P.hasEvent,event);check(event,S.attendee,person(who))
        return rec('Calendar '+('1' if who==1 else '2'),f'{text(event,S.startDate)[:16].replace("T"," ")} · {name(event)}',person(who),event)
    case(2,'Which meeting appears in both calendars in July 2025, and how are the two people related?',
         [calendar(1,ev),calendar(1,ev2),calendar(13,ev),rec('Contact','Person 1 lists Person 2 as a '+text(rel,P.relationshipType)+'.',rel)],
         ['PhD supervision on Google Meet, colleagues','Paper review on Teams, colleagues','PhD supervision on Google Meet, relatives'])
    hobby,club,job=(obj(17,x) for x in ('hobby_0','membership_0','employment_1'))
    check(hobby,P.owner,person(17));check(club,P.owner,person(17))
    case(3,'Which hobby and club membership are both recorded from January 2024?',
        [rec('Hobby',f'{name(hobby)} · from {date(hobby)}',hobby),
         rec('Employment',f'{text(job,S.roleName)} · from {date(job)}',job),
         rec('Club membership',f'{name(club)} · from {date(club)}',club)],
        ['Rowing and Riverside Rowing Club','Rowing without a recorded membership','Photography and Riverside Rowing Club'])
    e,a,b,pay=(obj(14,x+'_from_2024-01-01') for x in ('event_meeting_264','email_21','email_36','income_8'))
    role=val(e,P.underRole);org=val(role,S.worksFor)
    check(a,S.about,e);check(pay,P.period,role);check(pay,S.sender,org)
    assert val(b,S.about)!=e
    case(4,'Which employer connects the March conference call, its follow-up email and the salary payment? Select all three records.',
        [rec('Meeting',f'{date(e)} · {name(e)} · {name(org)}',e,role,org),
         rec('Email',f'{date(b,S.dateCreated)} · {name(b)}',b),
         rec('Salary',f'{date(pay,S.orderDate)} · {name(org)} · EUR {float(val(pay,S.price)):,.2f}',pay,org),
         rec('Email',f'{date(a,S.dateCreated)} · {name(a)}',a)],
        ['University of Graz','FH Joanneum','University of Vienna'])
    visits=[]
    for d in ('05','08','10','13'):
        v=obj(35,('visit_5_4' if d=='10' else f'visit_pay_long35_place_supermarket_2_2024-01-{d}')+'_from_2024-01-01')
        check(person(35),P.hasLocationVisit,v)
        place=val(v,P.visitedPlace)
        visits.append(rec('Visit',text(v,S.startDate)[:16].replace('T',' ')+' · '+(text(v,P.visitPurpose).capitalize() if d=='10' else name(place)),v,place))
    case(5,'How many visits to HOFER are shown for 8–14 January 2024, and when did they start?',visits,
         ['Two, both at noon','Three, all at noon','Two, one in the morning and one at noon'])
    money=[]
    for s in ('income_59_from_2024-01-01','income_62_from_2026-05-01'):
        tx=obj(29,s);check(tx,S.recipient,person(29))
        money.append(rec(text(tx,P.transactionCategory).capitalize(),f'{date(tx,S.orderDate)} · {name(tx).split(" – ")[0]} · EUR {float(val(tx,S.price)):,.2f}',tx))
    case(6,'How did the income source and amount change from April to May 2026?',money,
        ['Salary rose by EUR 772','A pension replaced the salary and the amount fell by EUR 772','A pension replaced the salary at the same amount'])
    course=obj(42,'extra_period2');appt=obj(42,'extra_period2/appointment/2025-07-01')
    check(appt,P.period,course)
    def heart(d):
        o=obj(42,'obs_resting_hr_'+d);check(o,Namespace('http://www.w3.org/ns/sosa/').hasFeatureOfInterest,person(42))
        return rec('Resting heart rate',date(o,Namespace('http://www.w3.org/ns/sosa/').resultTime)+' · '+text(o,Namespace('http://www.w3.org/ns/sosa/').hasSimpleResult)+' bpm',o)
    case(7,'Which treatment appointment and resting heart rate reading fall within the course dates? Include the course record.',
        [rec('Treatment',f'{name(course)} · {date(course)} to {date(course,S.endDate)}',course),
         heart('2025-06-30'),rec('Appointment',f'{date(appt)} · {name(course)}',appt,course),heart('2025-07-01')],
        ['1 July and 85 bpm','1 July and 86 bpm','30 June and 85 bpm'])
    tutorials=[]
    for i,d in ((1,'01'),(0,'05')):
        study=obj(8,f'extra_period{i}');tut=obj(8,f'extra_period{i}/tutorial/2024-08-{d}');mail=URIRef(str(tut)+'/invitation')
        check(tut,P.duringStudy,study);check(mail,S.about,tut);check(mail,S.sender,val(study,P.agent))
        tutorials.extend([rec('Tutorial',f'{date(tut)} · {name(study)} · {text(study,S.provider)}',tut,study),
                          rec('Invitation',f'Sent {date(mail,S.dateCreated)} · {name(mail)} · {text(study,S.provider)}',mail,study)])
    case(8,'Which course and invitation belong to the tutorial on 5 August 2024? Select the tutorial and its invitation.',
         [tutorials[0],tutorials[3],tutorials[2],tutorials[1]],
         ['Data analysis, Continuing Education Centre','Business English, Continuing Education Centre','Business English, Language Centre'])
    journeys=[]
    for s in ('commute_149_from_2024-01-01_journey','agenda_2025-02-03_0_in_from_2025-02-01_journey'):
        j=obj(11,s);home=val(j,P.atHome);work=val(j,S.location)
        journeys.append(rec('Commute',date(j)+' · From '+text(home,S.addressLocality)+' to '+name(work),j,home,work))
    case(9,'What changed between the two recorded commutes?',journeys,
        ['The workplace changed and the starting town stayed the same','The starting town changed from Schwaz to Innsbruck and the workplace stayed the same','Both the starting town and workplace changed'])
    title,home,vehicle=(obj(67,x) for x in ('title_0','housing_0','extra_period3'))
    check(title,P.asset,val(home,P.asset))
    car=val(vehicle,P.asset)
    case(10,'When did this person first drive the car to work? Mark the vehicle ownership record and any evidence of driving it to work.',
        [rec('Home ownership',f'{text(home,S.addressLocality)} · from {date(title)}',title,home),
         rec('Vehicle ownership',f'{name(car)} · {date(vehicle)} to {date(vehicle,S.endDate)}',vehicle,car),
         rec('Residence',f'{text(home,S.addressLocality)} · from {date(home)}',home)],
        ['1 February 2024','30 September 2024','The person never drove to work'])
    trip=obj(86,'trip_0');booking=val(trip,P.hasBooking);pay=obj(86,'booking_hotel_1_from_2024-01-01')
    other=val(pay,P.bookingForTrip);assert other!=trip
    case(11,'How much was paid for the family trip to Villach? Mark the trip, its transport booking and any payment linked to it.',
         [rec('Trip',f'{date(trip)} · {text(trip,P.destination)} · {text(trip,P.travelPurpose)}',trip),
          rec('Transport booking',f'{name(booking)} · listed price EUR {float(val(booking,S.price)):,.2f}',booking,trip),
          rec('Hotel payment',f'{date(pay,S.orderDate)} · {text(other,P.destination)} · EUR {float(val(pay,S.price)):,.2f}',pay,other)],
         ['EUR 46.20','EUR 159.58','EUR 0.00'])
    interest,ev,order,food,meal=(obj(2,s) for s in ('entertainment_0','routine_30_from_2024-01-01','order_140_from_2025-09-01',
           'tx_103_from_2024-01-01','visit_pay_long02_place_shop_aida_2025-12-21_from_2025-09-01'))
    topic=val(interest,LL.preferenceTarget)
    check(person(2),LL.hasInterest,interest);check(ev,S.about,topic);check(order,S.category,topic)
    check(meal,S.category,val(food,S.category))
    case(12,'Which preference is explicitly stated and also reflected in an activity and a purchase? Mark the statement, activity and purchase.',
         [rec('Declared interest',text(topic,SKOS.prefLabel).capitalize(),interest,topic),
          rec('Restaurant visit',date(meal)+' · '+text(meal,S.description),meal),
          rec('Concert',date(ev)+' · '+text(ev,S.description),ev),
          rec('Groceries',date(food,S.orderDate)+' · '+text(food,S.description),food),
          rec('Online order',date(order,S.orderDate)+' · '+text(order,S.description),order)],
         ['A vegetarian diet only','Classical music only','Classical music and a vegetarian diet'])
    return cases,keys

if __name__=='__main__':
    cases,keys=build_cases(observed())
    print([(c['id'],len(c['records'])) for c in cases])
