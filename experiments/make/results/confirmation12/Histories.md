# What changed in each of the 24 histories

S uses the rule-based planner. P uses the LLM planner. Each pair shares one persona. The main table shows the standard refinement procedure after deterministic correction. The two preference columns count judgments that agreed in both presentation orders. A repair is a change from contradiction to no contradiction in both orders. These are automated judgments, not human ratings.

| Persona | Planner | Messages | Edits | Revision preferred | Original preferred | Repairs | Effect of refinement |
|---|:---:|---:|---:|---:|---:|---:|---|
| AT · expat | P | 19 | 0 | 0 | 0 | 0 | No retained change. |
| AT · expat | S | 49 | 1 | 1 | 0 | 0 | Added Jonas to the weekly standup. The guard blocked another edit that removed both a name and a platform. |
| AT · freelancer | P | 27 | 0 | 0 | 0 | 0 | No retained change. |
| AT · freelancer | S | 24 | 2 | 1 | 1 | 0 | Added Webex to an invoicing review. A second edit dropped the word Freelancer from a meetup. |
| AT · frequent traveler | P | 28 | 2 | 2 | 0 | 0 | Expanded Pipeline to Pipeline review twice. The judge preferred this, although the schedule only said Pipeline. |
| AT · frequent traveler | S | 43 | 3 | 3 | 0 | 0 | Added two participant names and identified Zoom for a business review. |
| AT · healthcare worker | P | 28 | 3 | 3 | 0 | 0 | Added Luca and Eva to separate invitations and expanded an abbreviated date. A missing visit was recovered during generation. |
| AT · healthcare worker | S | 37 | 0 | 0 | 0 | 0 | No retained change. |
| DE · expat | P | 20 | 0 | 0 | 0 | 0 | No retained change. |
| DE · expat | S | 64 | 0 | 0 | 0 | 0 | Seven proposed changes would have removed meeting platforms. All seven were vetoed. |
| DE · gig worker | P | 20 | 1 | 1 | 0 | 1 | Changed a review invitation to a team sync. The paired judge counted this as a repair, while the single-message screen did not flag the original. |
| DE · gig worker | S | 8 | 0 | 0 | 0 | 0 | No retained change. |
| DE · healthcare worker | P | 13 | 0 | 0 | 0 | 0 | No retained change. |
| DE · healthcare worker | S | 30 | 2 | 0 | 2 | 0 | The writer produced two calendar titles consisting only of a slash. Revision copied the slash over Clinical Case Discussion and Staff Meeting. |
| DE · student | P | 41 | 0 | 0 | 0 | 0 | No retained change. |
| DE · student | S | 61 | 0 | 0 | 0 | 0 | No retained change. |
| FR · freelancer | P | 14 | 3 | 2 | 0 | 2 | Two invitations said online for client-site meetings. Revision corrected both and fixed one meeting topic. A third edit changed only date formatting. |
| FR · freelancer | S | 27 | 2 | 0 | 2 | 0 | Shortened the names of a network meetup and a client project kickoff, losing useful detail. |
| FR · frequent traveler | P | 18 | 1 | 0 | 1 | 0 | Added Camille but shortened Monthly pipeline review to Pipeline. The judge preferred the original. |
| FR · frequent traveler | S | 117 | 1 | 1 | 0 | 0 | Added Louis to the team sync. Five other proposals were blocked. |
| FR · gig worker | P | 14 | 0 | 0 | 0 | 0 | No retained change. |
| FR · gig worker | S | 7 | 0 | 0 | 0 | 0 | No retained change. |
| FR · student | P | 31 | 2 | 2 | 0 | 0 | Added Léa to a campus invitation and spelled out a date. |
| FR · student | S | 59 | 4 | 4 | 0 | 0 | Specified the lecture topic, two lecture dates and locations, and the details of a supervisor meeting. |

The French freelancer’s third P edit received a tie. Eleven histories retained no edits. One further history, the Austrian freelancer under S, had one preference in each direction. All nine positive and all three negative histories are included.

## Examples from the standard procedure

The extracts below show all 27 retained changes. The meeting time and planned topic are provided to check the revision independently.

### AT · expat S · 2026-03-16 09:00

Scheduled topic **Weekly Team Standup** · office · Contact Jonas

- Before — Invitation to Weekly Team Standup
- After — Invitation to Weekly Team Standup with Jonas
- Model judgment — revision preferred. The factual labels were unchanged.

### AT · freelancer S · 2026-02-02 15:00

Scheduled topic **Monthly Invoicing Review (Webex)** · online · Contact Eva

- Before — Invitation to Monthly Invoicing Review
- After — Invitation to Monthly Invoicing Review (Webex)
- Model judgment — revision preferred. The factual labels were unchanged.

### AT · freelancer S · 2026-01-16 16:45

Scheduled topic **Freelancer Network Meetup** · cafe · Contact Eva

- Before — Invitation for Freelancer Network Meetup with Eva
- After — Invitation for Network Meetup with Eva
- Model judgment — original preferred. The factual labels were unchanged.

### AT · frequent traveler P · 2026-03-16 09:00

Scheduled topic **Pipeline** · online · Contact Pia

- Before — Invite: Pipeline 2026-03-16 online. Start time: 09:00.
- After — Invite: Pipeline review 2026-03-16 online. Start time: 09:00.
- Model judgment — revision preferred. The factual labels were unchanged.

### AT · frequent traveler P · 2026-03-30 09:00

Scheduled topic **Pipeline** · online · Contact Pia

- Before — Invite: Pipeline 2026-03-30 online. Start time: 09:00.
- After — Invite: Pipeline review 2026-03-30 online. Start time: 09:00.
- Model judgment — revision preferred. The factual labels were unchanged.

### AT · frequent traveler S · 2026-01-05 09:00

Scheduled topic **Weekly Sales Pipeline Review** · office · Contact Jonas

- Before — Invitation to Weekly Sales Pipeline Review
- After — Invitation to Weekly Sales Pipeline Review with Jonas
- Model judgment — revision preferred. The factual labels were unchanged.

### AT · frequent traveler S · 2026-01-02 10:00

Scheduled topic **Monthly Business Review (Zoom)** · online · Contact Eva

- Before — Invitation to Monthly Business Review
- After — Invitation to Monthly Business Review with Eva
- Model judgment — revision preferred. The factual labels were unchanged.

### AT · frequent traveler S · 2026-02-02 10:00

Scheduled topic **Monthly Business Review (Zoom)** · online · Contact Eva

- Before — Invitation to Monthly Business Review
- After — Invitation to Monthly Business Review (Zoom)
- Model judgment — revision preferred. The factual judgments disagreed or were uncertain.

### AT · healthcare worker P · 2026-03-03 08:00

Scheduled topic **Therapy Team** · office · Contact Luca

- Before — Invite: Therapy Team 03/03 08:00 office
- After — Invite: Therapy Team Meeting with Luca 03/03 08:00 office
- Model judgment — revision preferred. The factual labels were unchanged.

### AT · healthcare worker P · 2026-03-17 08:00

Scheduled topic **Therapy Team** · office · Contact Luca

- Before — Invite: Therapy Team 03/17 08:00 office
- After — Invite: Therapy Team 17 March 2026 08:00 office
- Model judgment — revision preferred. The factual judgments disagreed or were uncertain.

### AT · healthcare worker P · 2026-03-04 10:00

Scheduled topic **1:1 Manager** · office · Contact Eva

- Before — Invite: 1:1 Manager 03/04 10:00 office
- After — Invite: 1:1 Manager with Eva 03/04 10:00 office
- Model judgment — revision preferred. The factual labels were unchanged.

### DE · gig worker P · 2026-02-03 15:00

Scheduled topic **Weekly sync** · office · Contact Dani

- Before — Invitation to review
- After — Invitation to team sync
- Model judgment — revision preferred. The paired judge marked a repair.

### DE · healthcare worker S · 2026-03-30 15:30

Scheduled topic **Clinical Case Discussion with Kai** · office · Contact Kai

- Before — Invitation to Clinical Case Discussion with Kai
- After — Invitation to / with Kai
- Model judgment — original preferred. The factual labels were unchanged.

### DE · healthcare worker S · 2026-03-31 10:45

Scheduled topic **Staff Meeting (Webex)** · online · Contact Iris

- Before — Invitation to Staff Meeting (Webex)
- After — Invitation to / (Webex)
- Model judgment — original preferred. The factual judgments disagreed or were uncertain.

### FR · freelancer P · 2026-02-03 10:00

Scheduled topic **Weekly Client Check-in** · client · Contact Léa

- Before — Invitation: Project review on 2026-02-03 at 10:00 online.
- After — Invitation: Weekly Client Check-in on 2026-02-03 at 10:00 with Léa at client.
- Model judgment — revision preferred. The paired judge marked a repair.

### FR · freelancer P · 2026-02-16 10:00

Scheduled topic **Weekly Client Check-in** · client · Contact Léa

- Before — Invitation: Weekly Client Check-in on 2026-02-16 at 10:00 online.
- After — Invitation: Weekly Client Check-in on 2026-02-16 at 10:00 at the client.
- Model judgment — revision preferred. The paired judge marked a repair.

### FR · freelancer P · 2026-03-02 10:00

Scheduled topic **Weekly Client Check-in** · online · Contact Noé

- Before — Invitation: Weekly Client Check-in on 2026-03-02 at 10:00 online.
- After — Invitation: Weekly Client Check-in on 02 March 2026 at 10:00 online.
- Model judgment — tie. The factual labels were unchanged.

### FR · freelancer S · 2026-01-26 14:00

Scheduled topic **Freelancer Network Meetup** · cafe · Contact Louis

- Before — Invitation to Freelancer Network Meetup
- After — Invitation to Freelancer meetup
- Model judgment — original preferred. The factual labels were unchanged.

### FR · freelancer S · 2026-03-03 13:30

Scheduled topic **Client Project Kickoff with Léa (Webex)** · online · Contact Léa

- Before — Invitation to Client Project Kickoff with Léa (Webex)
- After — Invitation to Client Kickoff with Léa (Webex)
- Model judgment — original preferred. The factual labels were unchanged.

### FR · frequent traveler P · 2026-03-16 09:00

Scheduled topic **Pipeline** · online · Contact Camille

- Before — Invitation: Monthly pipeline review on 16 March 2026 at 09:00 online.
- After — Invitation: Pipeline with Camille on 16 March 2026 at 09:00 online.
- Model judgment — original preferred. The factual labels were unchanged.

### FR · frequent traveler S · 2026-03-18 09:06

Scheduled topic **Regional Team Sync** · office · Contact Louis

- Before — Invitation to Regional Team Sync
- After — Invitation to Regional Team Sync with Louis
- Model judgment — revision preferred. The factual labels were unchanged.

### FR · student P · 2026-02-02 11:00

Scheduled topic **Supervisor** · campus · Contact Léa

- Before — Invite: campus 2026-02-02 11:00
- After — Invite: Léa campus 2026-02-02 11:00
- Model judgment — revision preferred. The factual labels were unchanged.

### FR · student P · 2026-03-11 10:30

Scheduled topic **Lecture** · campus · Contact Léa

- Before — Invitation to lecture at campus on 11 Mar at 10:30 with Léa.
- After — Invitation to lecture at campus on 11 March 2026 at 10:30 with Léa.
- Model judgment — revision preferred. The factual labels were unchanged.

### FR · student S · 2026-02-25 10:00

Scheduled topic **Lecture** · campus · Contact Noé

- Before — Invitation to Lecture
- After — Invitation to Lecture on 25 February 2026 at campus
- Model judgment — revision preferred. The factual labels were unchanged.

### FR · student S · 2026-03-04 10:00

Scheduled topic **Lecture** · campus · Contact Noé

- Before — Invitation to Lecture
- After — Invitation to Lecture on 04 March 2026 at campus
- Model judgment — revision preferred. The factual labels were unchanged.

### FR · student S · 2026-01-27 10:15

Scheduled topic **Lecture: Advanced Topics** · campus · Contact Léa

- Before — Invitation to Lecture
- After — Invitation to Lecture: Advanced Topics
- Model judgment — revision preferred. The factual labels were unchanged.

### FR · student S · 2026-03-10 11:30

Scheduled topic **Thesis Supervisor Meeting** · campus · Contact Léa

- Before — Invitation to Thesis Supervisor Meeting
- After — Invitation to Thesis Supervisor Meeting on 10 March 2026 at campus with Léa
- Model judgment — revision preferred. The factual labels were unchanged.
