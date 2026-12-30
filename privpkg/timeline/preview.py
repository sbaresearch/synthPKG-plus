"""Read-only, self-contained timeline and evidence viewer for a generated RDF graph."""
from datetime import date
from html import escape

from rdflib import Graph, RDF
from rdflib.namespace import FOAF

from privpkg.namespaces import PRIVPKG as SP, SCHEMA as S
from privpkg.domains import PERIOD_DOMAINS

_COLOURS = {"job": "#14665f", "residence": "#1b6197", "study": "#735896",
            "care": "#973962", "club": "#956315", "hobby": "#396a40",
            "treatment": "#a14b30", "retirement": "#645f54", "ownership": "#39568d"}


def render(graph: Graph) -> str:
    """Render the observation window. Filters use node identity, never display labels."""
    value = graph.value
    history = value(predicate=RDF.type, object=SP.History)
    start = value(history, S.startDate).toPython()
    end = value(history, S.endDate).toPython()
    days = (end - start).days + 1

    def name(node):
        return str(value(node, FOAF.name) or value(node, S.name) or str(node).rsplit("/", 1)[-1])

    def kind(node):
        return str(value(node, SP.kind)).replace("_", " ")

    def owner(period):
        return value(period, SP.owner)

    def label(period):
        asset = value(period, SP.asset)
        extra = f" · {name(asset)}" if asset and name(asset) not in name(period) else ""
        domain = PERIOD_DOMAINS[kind(period)].replace("_", " ").capitalize()
        return escape(f"{domain} · {name(period)}{extra}")

    periods = sorted(graph.subjects(RDF.type, SP.Period),
                     key=lambda p: (name(owner(p)), str(owner(p)), kind(p), value(p, S.startDate), str(p)))
    keys = {p: str(i) for i, p in enumerate(periods)}
    owners = list(dict.fromkeys(owner(p) for p in periods))
    people = {o: str(i) for i, o in enumerate(owners)}
    options = "".join(f'<option value="{k}">{escape(name(o))}</option>' for o, k in people.items())

    years = []
    for year in range(start.year, end.year + 1):
        a, b = max(date(year, 1, 1), start), min(date(year, 12, 31), end)
        width = 100 * ((b - a).days + 1) / days
        years.append(f'<span style="width:{width:.6f}%">{year if width > 7 else ""}</span>')
    ruler = "".join(years)
    lanes = []
    for o, person in people.items():
        lanes.append(f'<section data-owner="{person}"><div class="grid"><h3>{escape(name(o))}</h3>'
                     f'<div class="years">{ruler}</div></div>')
        for p in (p for p in periods if owner(p) == o):
            first, last = value(p, S.startDate).toPython(), value(p, S.endDate)
            a, b = max(first, start), min(last.toPython() if last else end, end)
            if a > b:
                continue
            left, width = 100 * (a - start).days / days, 100 * ((b - a).days + 1) / days
            colour = _COLOURS.get(kind(p), "#344657")
            lanes.append(f'<button class="grid lane" data-key="{keys[p]}" aria-pressed="false">'
                         f'<span>{label(p)}<small>{first} – {last or "open"}</small></span>'
                         f'<span class="track" aria-hidden="true"><span class="years">{ruler}</span>'
                         f'<i style="left:{left:.6f}%;width:{width:.6f}%;background:{colour}"></i>'
                         '</span></button>')
        lanes.append('</section>')

    def row(record):
        period = value(record, SP.period) or value(record, SP.affectedPeriod)
        o = owner(period)
        refs = [period] + [ref for pred in (SP.atHome, SP.usesVehicle)
                           for ref in sorted(graph.objects(record, pred)) if ref in keys]
        linked = " ".join(keys[x] for x in refs)
        payment = (record, RDF.type, SP.Payment) in graph
        category = "Payment" if payment else "Transition" if (record, RDF.type, SP.Transition) in graph else "Activity"
        when = value(record, S.orderDate if payment else S.startDate) or value(record, SP.lifeEventDate)
        if payment:
            payer, payee = value(record, S.sender), value(record, S.recipient)
            context = f"{name(payer)} → {name(payee)}"
            amount = f'{value(record, S.price).toPython():,.2f} {value(record, S.priceCurrency)}'
        else:
            context = ", ".join(sorted(name(x) for x in graph.objects(record, S.attendee) if x != o))
            amount = str(value(record, SP.mode) or "")
        evidence = "<br>".join(label(ref) for ref in refs)
        cells = (f'<tr data-person="{people[o]}" data-refs="{linked}" data-type="{category}">'
                 f'<td>{escape(str(when))}</td><td>{escape(name(o))}</td><td>{escape(kind(record).capitalize())}</td>'
                 f'<td><details><summary>{escape(name(record))}</summary>{evidence}'
                 f'<code>{escape(str(record))}</code></details><small>{escape(context)}</small></td>'
                 f'<td>{escape(amount)}</td></tr>')
        return str(when), str(record), cells

    records = {r for t in (SP.Activity, SP.Transition, SP.Payment) for r in graph.subjects(RDF.type, t)}
    rows = "".join(cells for _, _, cells in sorted(map(row, records)))
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SynthPKG · Personal histories</title><style>{_STYLE}</style>
<main><header><strong>SYNTHPKG &nbsp; / &nbsp; FICTIONAL DATA &nbsp; / &nbsp; AUTHOR VIEW</strong><span>{start} – {end}</span></header>
<h1>Personal histories</h1>
<p>Select a period to see its linked activities and payments. Bars share the same date scale.
Open periods have no recorded end date. Transitions show private reference facts for authors.</p>
<nav aria-label="Record filters"><label>Owner <select id="person"><option value="">All owners</option>{options}</select></label>
<label>Records <select id="type"><option value="">All records</option><option>Transition</option>
<option>Activity</option><option>Payment</option></select></label>
<button id="reset">Clear filters</button><a href="#evidence" id="count" aria-live="polite">{len(records):,} records ↓</a></nav>
{''.join(lanes)}
<h2 id="evidence">Linked records</h2><p id="scope">All periods. Expand a record for its source periods and RDF identifier.</p>
<div class="scroll"><table><thead><tr><th>Date</th><th>Owner</th><th>Kind</th><th>Record and participants</th>
<th>Amount or mode</th></tr></thead><tbody>{rows}</tbody></table></div>
<p id="empty" hidden>No records match these filters.</p>
</main><script>{_SCRIPT}</script></html>"""


_STYLE = """
*{box-sizing:border-box}body{margin:0;color:#163343;background:#f6f7f5;font:15px/1.45 system-ui,sans-serif}
main{width:min(1120px,94%);margin:32px auto 80px}header,nav{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header{border-top:4px solid #14665f;justify-content:space-between;padding-top:14px;letter-spacing:.08em;font-size:12px}
h1,h2{font:normal clamp(30px,5vw,46px)/1.1 Georgia,serif;margin:26px 0 8px}h2{font-size:30px;scroll-margin-top:100px}
p,small{color:#48616b}p{margin:8px 0 20px;max-width:80ch}small,code{display:block;font-size:12px;overflow-wrap:anywhere}
nav{position:sticky;top:0;z-index:2;padding:12px 0;background:#f6f7f5;border-bottom:1px solid #bccbc9;font-size:14px}
button,select{font:inherit;color:inherit;cursor:pointer;background:white;border:1px solid #b1c6c3;padding:6px;border-radius:4px}
button:hover,button[aria-pressed=true]{background:#e2f2ed}button[aria-pressed=true]{box-shadow:inset 4px 0 #14665f}
a{margin-left:auto;color:#14665f;font-weight:650}section{margin:20px 0 26px;background:white;border:1px solid #cdd9d7}
.grid{display:grid;grid-template-columns:33% 1fr;align-items:center;padding:0 12px;gap:8px}
h3{margin:12px 0;font-size:17px}.years{display:flex;font-size:12px;color:#516c73;font-variant-numeric:tabular-nums}
.years span{border-left:1px solid #d5e0de;text-indent:6px;overflow:hidden}
.lane{width:100%;border:0;border-top:1px solid #edf1f0;font-size:14px;text-align:left;border-radius:0;overflow-wrap:anywhere}
.lane>span:first-child{padding:7px 0}.track{position:relative;align-self:stretch}.track .years{position:absolute;inset:0;color:transparent}
i{position:absolute;top:calc(50% - 6px);height:12px;min-width:2px;border-radius:2px}
.scroll{overflow:auto;background:white;border:1px solid #cdd9d7}table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:10px;vertical-align:top;border-bottom:1px solid #e6eceb}th{background:#e4eeeb}
td:first-child,td:last-child{white-space:nowrap;font-variant-numeric:tabular-nums}td:last-child,th:last-child{text-align:right}
summary{cursor:pointer;font-weight:600}details[open]{color:#145c58}code{max-width:38ch;margin-top:8px}
[hidden]{display:none!important}@media(max-width:700px){nav{gap:7px}.grid{grid-template-columns:43% 1fr;padding:0 7px}
.years{font-size:10px}.years span{text-indent:1px}.lane{font-size:12px}small{font-size:11px}h2{scroll-margin-top:170px}
select{max-width:140px}table{min-width:740px}}@media print{nav{display:none}section,tr{break-inside:avoid}i{print-color-adjust:exact}}
"""

_SCRIPT = """
const byId = id => document.getElementById(id);
const owner = byId('person'), type = byId('type');
const lanes = document.querySelectorAll('.lane'), rows = document.querySelectorAll('tbody tr');
let active = null;
function update() {
  let n = 0;
  document.querySelectorAll('section').forEach(s => s.hidden = !!owner.value && s.dataset.owner !== owner.value);
  lanes.forEach(b => b.setAttribute('aria-pressed', b === active));
  rows.forEach(r => {
    const d = r.dataset;
    r.hidden = (owner.value && d.person !== owner.value) || (type.value && d.type !== type.value)
        || (active !== null && !d.refs.split(' ').includes(active.dataset.key));
    if (!r.hidden) n++;
  });
  byId('empty').hidden = n !== 0;
  byId('count').textContent = n.toLocaleString() + (n === 1 ? ' record ↓' : ' records ↓');
  byId('scope').textContent = (active ? active.firstChild.firstChild.textContent : 'All periods')
      + '. Expand a record for its source periods and RDF identifier.';
}
lanes.forEach(b => b.onclick = () => {active = b === active ? null : b; update()});
owner.onchange = () => {active = null; update()};
type.onchange = update;
byId('reset').onclick = () => {owner.value = type.value = ''; active = null; update()};
update();
"""
