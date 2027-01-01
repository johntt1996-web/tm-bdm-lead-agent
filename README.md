# Lead and tender monitoring agent for a TM Business Development Manager

A demo of an AI workflow that finds new jobs needing traffic management before competitors do. It reads planning applications, tender notices and construction news. It summarises each project, decides what the BDM should do next, and drafts a short intro email to the main contractor where that makes sense. **The BDM approves every email. Nothing is sent automatically.**

The council, companies, references and sites in the examples are made up.

## The workflow (runs every weekday at 6am)

| Step | What happens | Tool |
|---|---|---|
| 1. Collect | Pull new records from each source (see below) into one folder as raw text, one file per record. | Scheduled script |
| 2. Remove duplicates | Skip any reference already seen. Tender notices and planning records are often re-published when they're edited. | Lead tracker sheet / CRM |
| 3. Pre-filter | `prefilter.py` scores each record on highway and TM keywords. It drops householder applications, tree works and adverts before they cost an AI call. | No AI |
| 4. Read and summarise | The AI reads each remaining record with `agent_prompt.md` and returns a structured lead (`lead.schema.json`). | AI |
| 5. Check | `check_lead.py` checks the lead against the raw text: every fact and name quoted really appears, there are no made-up dates, values or contractors, no emails to individuals, and email rules are followed. A failed lead goes back to the AI once, then to a person. | No AI |
| 6. BDM queue | Leads land in the tracker sorted by score, each with its next action: email contractor, research contractor, watch for the tender award, bid direct, or rejected. | Sheet / CRM |
| 7. Approve and send | The BDM edits the draft, adds a business email address they've checked, and sends it from their own mailbox. | Human |
| 8. Weekly report | Monday summary: new leads, emails sent, replies, tenders closing soon. | Sheet |

## Sources

| Source | What it gives | How to collect |
|---|---|---|
| Council planning portals | New and decided applications. The best signals are s278 / s38 highway works, new accesses and Construction Traffic Management Plan conditions. Approved Construction Management Plans often name the principal contractor. | Most councils publish a weekly list of applications. Use official feeds or open data where they exist, check each site's terms, and collect politely (a few requests per minute). |
| Contracts Finder and Find a Tender (UK government) | Public tenders for resurfacing, highways, utilities and TM services, plus award notices that name the winning contractor. | Official search and API (open contracting data). |
| Street works permit data | Upcoming roadworks permits by street and promoter. Shows which utility contractors are busy in your area. | Published permit open data, where available. |
| Construction news | Contract wins that name the main contractor. | RSS feeds or email alerts into a mailbox the script reads. |

## Legal and good practice (UK)

- **Email marketing law (PECR):** cold emails to companies (Ltd, PLC, LLP) are allowed if you say who you are and give an easy way to opt out. Sole traders and some partnerships count as individuals and need consent first. That's why the agent never targets individuals, and every email ends with an opt-out line.
- **UK GDPR:** use generic business addresses (info@, estimating@) where possible. Keep the opt-out list, and never email someone again after they opt out. Record your "legitimate interest" reasoning once.
- **Accuracy:** the email may only claim what's listed in `company_profile.json`. The checker blocks accreditations, prices and numbers that aren't in the record or the profile.

## Files

| File | What it is |
|---|---|
| `agent_prompt.md` | The system prompt: strip the noise, score relevance with quoted evidence, summarise, set the timeline and size (stated or estimated), parties, next action, email rules and hard rules. |
| `lead.schema.json` | JSON Schema for one lead. |
| `company_profile.json` | Made-up TM firm profile: patch, services, and the only claims the email may make. Replace it with the real firm's details. |
| `prefilter.py` | Keyword scoring before the AI step. No AI, no internet. |
| `check_lead.py` | Rules checker for the AI's lead. Python standard library only. |
| `examples/raw/` | 4 messy made-up source records: a decided planning application with a CTMP extract, a householder extension, a council resurfacing tender, and a news story. |
| `examples/lead_*.json` | The correct lead for each raw record, plus 3 versions with 17 planted mistakes in total. |

## Test results

```bash
python3 prefilter.py examples/raw
```

The householder extension is dropped (score −11). The other three go to the AI (+25, +19, +6).

```bash
python3 check_lead.py examples/lead_planning_26-01482-FUL_bad.json examples/raw/planning_26-01482-FUL.txt
```

| Lead | Result |
|---|---|
| Planning 26/01482/FUL (retail + s278 junction) | PASS. Score 92. Email to Corran Build Ltd, the named principal contractor |
| Planning 26/01519/HOU (house extension) | PASS. Rejected, private individual not stored |
| Tender NDC-2026-0417 (resurfacing, £1.2–1.6m) | PASS. Watch for the award notice: the TM is inside the main contract, and the BDM could also approach likely bidders |
| News: Eastbrook Academy (£14m) | PASS. Score 58. Email to Corran Build, with the "spring" start flagged as an estimate |
| Bad versions | **17 of 17 planted mistakes caught**: paraphrased quote, wrong postcode, invented start date, made-up value, invented company, "!", "leading", wrong number of weeks, bullet points, two claims at once, an ISO claim not in the profile, an email address in the body, missing opt-out, an individual kept as a lead, an individual targeted, an email on a research action, and an email for a tender with no contractor yet |

The prompt hasn't been run against a live AI model yet. Next step: feed each raw record and the profile to the model, then run `check_lead.py` on what comes back.
