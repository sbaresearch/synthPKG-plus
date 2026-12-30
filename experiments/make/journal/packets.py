"""Generate two independent offline review packets. No source keys, query outputs or gold."""

import html
import zipfile

from rdflib import Graph

from .common import read


def page(title, body):
    return (
        """<!doctype html><meta charset="utf-8"><title>"""
        + title
        + """</title>
<style>body{margin:2em auto;max-width:970px;padding:0 20px;font:16px/1.5 system-ui;color:#162f43}
header {position:sticky;top:0;background:white;padding:8px 0;border-bottom:2px solid #14756b}
input{font-size:16px;width:75%;padding:.4em}article{border-bottom:1px solid #abc;padding:12px 0}
code {font-size:14px;color:#0c6154}h2{font-size:18px;margin:6px 0} p{margin:4px 0}
td,th{vertical-align:top;text-align:left;padding-right:1em}tr:nth-child(odd){background:#f0f7f8}
td{overflow-wrap:anywhere}table{width:100%}td:first-child{width:26%}</style>
<header><b>"""
        + title
        + """</b><br><input type="search" aria-label="Filter records" placeholder="Search any identifier, date, place or name" oninput="for(let e of document.querySelectorAll('article'))e.hidden=!e.textContent.toLowerCase().includes(this.value.toLowerCase())"></header>"""
        + body
    )


def packets(cq, external, target):
    from .competency import rendered

    def esc(term):
        return html.escape(rendered(term))

    g = Graph().parse(cq / "evidence.ttl")
    cards = []
    for node in sorted(set(g.subjects()), key=str):
        content = "".join(
            f"<tr><td>{esc(p.split('/')[-1].split('#')[-1])}</td><td>{esc(o)}</td></tr>"
            for p, o in sorted(
                g.predicate_objects(node), key=lambda p: (str(p[0]), str(p[1]))
            )
        )
        cards.append(
            f"<article><h2><code>{esc(node)}</code></h2><table>{content}</table></article>"
        )
    casecards = []
    for case, data in read(external / "case-records.json").items():
        body = "<article><h2>" + esc(case) + " · shared calendar entries</h2>"
        for e in data["events"]:
            body += f"""<p><b>{esc(e["id"])} · {esc(e["start"])} to {esc(e["end"] or "unknown end")}</b>
            {esc(e["title"])} · {esc(e["location"])} {esc(e["mode"])} · {esc(", ".join(e["participants"]))}<br>
            {esc(e["description"])}</p>"""
        casecards.append(body + "</article>")
        for m in data["messages"]:
            casecards.append(f"""<article><b>{esc(case)} · {esc(m["id"])} · {esc(m["date"])} ·
            {esc(m["contact"] or "unknown contact")}</b><p>{esc(m["text"])}</p></article>""")
    target.mkdir(parents=True, exist_ok=True)
    for who in "AB":
        with zipfile.ZipFile(
            target / f"Reviewer-{who}.zip", "w", zipfile.ZIP_DEFLATED
        ) as z:
            z.writestr("START.txt", GUIDE)
            z.writestr(
                "personal-history.html",
                page("Observed personal records", "".join(cards)),
            )
            z.writestr(
                "calendar-messages.html",
                page("Meetings and messages", "".join(casecards)),
            )
            z.write(cq / f"cq-review-{who}.csv", f"cq-review-{who}.csv")
            z.write(external / f"links-{who}.csv", f"links-{who}.csv")
            z.write(external / f"Rater-{who}.html", f"Rater-{who}.html")


GUIDE = """Work independently. Keep the two tasks separate. Use only the supplied fictional records.
Complete the calendar ratings before opening the messages. Keep the original identifiers intact.

1. Open Rater in a browser and follow its instructions. Export the ratings as JSON before closing.
2. Open personal-history.html. The search box filters whole records. The record heading is its ID.
Use cq-review to answer the twelve questions, with one JSON array of rows in answer_and_ids. Follow
the column order shown. Put values, dates and IDs in double quotes, including amounts. For example
[["records/example","2025-01-01","25"]]. Use the short IDs shown, retain duplicate rows and use []
for a known empty answer. Enter ambiguous or insufficient if appropriate. Explain each answer.
3. For each row in links, look up the case and message in calendar-messages.html. Search for the
case ID alone to see all its meetings and messages. Include only meetings the message actually refers
to. Use people, purpose and surrounding conversation. Shared contacts or dates alone are insufficient.
In linked_events enter the event ID, space-separated unique IDs in ascending order, none or uncertain.
For time, place_channel and people enter agree, conflict or unknown for each event in the same order.
Use unknown for all three fields for none and uncertain. Compare the same version of a plan. Resolve
relative dates from the message date. Omitted participants do not necessarily imply a contradiction.
Require independent evidence for a link before scoring any field. Explain linked and uncertain cases.
4. Save both CSV files as UTF-8 comma-delimited text. Return the two CSV files and exported JSON
privately to the coordinator. Do not compare answers before both independent reviews are complete.
"""
