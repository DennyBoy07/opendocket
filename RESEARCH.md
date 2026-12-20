# Clio (original) — exact feature list, counted BEFORE building OpenDocket

Researched 20 Dec 2026. Original: Clio — cloud legal practice management (Clio Manage + Clio Grow + Clio Work).
Pricing: Starter $49/user/mo (annual), Core, Signature, Elite; 7-day trial, no free plan.
Sources: clio.com/pricing (P) · lawfirmsoftwareguide.com/reviews/clio (LFSG) · lexgrid.legal/compare/case-management/clio-review (LEX) · techshark.io/tools/clio (TS) · companyview.io/software/clio-grow (CV).

## TOTAL: 62 features

### Matters & contacts (10)
1. Matter CRUD + auto matter numbers, open / on-hold / closing / closed lifecycle — P, LFSG
2. Matter stages + kanban board — P (Signature)
3. Custom fields on matters, contacts, practice areas — P (Core)
4. Practice areas + matter types — LFSG
5. Contact management: people + companies — P
6. Matter parties & roles (client, opposing counsel, witness…) — LFSG
7. Conflict-of-interest check: fuzzy/Soundex name search + disposition — LFSG
8. Ethical walls / restricted matters + per-person visibility — P (Signature roles), LFSG
9. Matter notes & communications log — TS
10. Global search across matters, contacts, documents — P

### Calendar & tasks (6)
11. Calendar events + deadlines + reminders — P
12. Court-rules deadline calculator: trigger event + rule days, business-day math, jurisdiction rule packs (US federal + CA/NY/TX) — LFSG (CalendarRules engine)
13. Calendar sync: ICS export + Google/Outlook two-way sync — P — PARTIAL (ICS export built; live two-way sync is a BYOK/OAuth slot, needs the firm's Google/Microsoft account)
14. Task management + assignments + due dates — P
15. Task templates / templated task groups — P
16. Dockets: courts + docket entries — LFSG

### Documents (6)
17. Document storage + folders (unlimited) — P
18. Document upload/download + version history — LFSG
19. Document templates with merge fields — LFSG
20. Document automation: generate from template — LFSG
21. E-signature: signature requests + signer audit — LFSG (Grow e-sign)
22. Document sharing via client portal — P (Core portal)

### Time & billing (12)
23. Time tracking: timers + manual entries — P
24. Expense tracking — P
25. Hourly billing + rate tables / rate cards — LFSG
26. Flat-fee billing — LFSG
27. Contingency billing — LFSG
28. Matter budgets — P (Elite)
29. Pre-bills / draft bills + approval workflow — LFSG
30. Batch invoicing — LFSG
31. Invoice options: payment plans, multi-currency, split bills — P (Signature)
32. LEDES 1998B/2000 e-billing export + UTBMS codes — LFSG
33. Online payments: card/ACH (Clio Payments, powered by LawPay) — P, LFSG — via Stripe BYOK slot
34. Accounts receivable aging — CV

### Trust & accounting (7)
35. Trust accounts + per-client trust ledgers — P
36. Trust receipts / payments / transfers — LFSG
37. Three-way reconciliation (bank / trust ledger / client ledger) — LFSG
38. Commingling safeguards: hard block on negative trust balance — LFSG
39. Apply trust to bills (trust → operating transfer) — LFSG
40. Operating accounting / general ledger (Clio Accounting) — P (FAQ)
41. Bank reconciliation (operating account) — P

### Client portal & comms (4)
42. Secure client portal: login, matter status, messages — P (Core)
43. Portal: view + pay invoices — P (Core)
44. Portal: view/download shared documents — P (Core)
45. Client messaging (secure messages in portal) — P (Core)

### Intake CRM / Grow (7)
46. Lead capture + lead pipelines / CRM stages — P (Elite/Grow)
47. Customizable intake forms — P (Elite)
48. Online appointment booking — P (Elite)
49. Consultation scheduling + reminders — P (Elite)
50. E-sign engagement letters — LFSG (Grow)
51. Automated follow-up email (SMTP BYOK) — P (Elite)
52. Referral + ad-spend tracking — P (Elite)

### Reports & dashboard (4)
53. Firm dashboard: productivity + revenue — P
54. Reports: profitability, productivity, trust, AR — P (Signature)
55. Custom reports builder (basic) — LFSG
56. Audit trail: every financial/status action logged — LFSG

### Platform (4)
57. Custom roles + granular permissions — P (Signature)
58. REST API + webhooks — P (integrations)
59. Data import/export: CSV contacts/matters/bills + Clio import — P (FAQ export)
60. AI assistant BYOK: draft client updates, draft bills, doc → task extraction — P (Core AI)

### Beyond-core / physical-only partials (2)
61. Legal research over 1B+ documents (Clio Work / Vincent) — P — PARTIAL: closed corpus, cannot be matched; BYOK slot researches the firm's own documents with the firm's own LLM key
62. Native mobile apps (iOS/Android) — P — PARTIAL: responsive web + installable PWA instead; no App Store app (needs paid Apple Developer account + native build)

## Existing free attempts (checked 20 Dec 2026 — none at Clio's level)
- **Openfront Law Firm** (openshiporg/openfront-law-firm, MIT, 164 commits, 1 release, 1 star, created Jul 2026, live demo law-firm.openship.org): the strongest attempt — intake, conflicts, matters, dockets, documents + e-sign, time/billing, trust + three-way reconciliation, portal, governance, GraphQL API/OAuth/webhooks, AI sidebar (BYOK OpenRouter). GAPS vs Clio: no court-rules deadline engine (deadlines recorded manually), no LEDES/UTBMS e-billing export, no online payments adapter (provider connections store credentials but add no adapter), no Google/Outlook calendar two-way sync, no matter budgets, no AI bill drafting / doc→task extraction, 1 star / 1 fork / single-org template ecosystem. Needs Postgres + Node 22 + S3.
- **Litigious** (tedrubin80/litigious, AGPL, 22 commits, 1 star, 0 releases, live demo litigious.online): cases, docs, time/billing, portal, Clio/MyCase/PracticePanther import, AI drafting BYOK. GAPS: no trust/IOLTA accounting, no three-way reconciliation, no conflict checking, no court-rules calendaring, no LEDES.
- **LexNebulis** (Apache-2.0, 1 star, 2 forks, single maintainer, v1.1.0 unreleased): matters, docs, calendars, time, billing, trust/IOLTA + three-way reconciliation, conflict checking (Soundex/Metaphone), e-sign, portal. GAPS: no Clio import, no LEDES, no Grow intake depth, no court-rules engine, SAML/SCIM still in development.
- **DeedBox** (deedbox-maintainers/deedbox-app, AGPL, 8 commits, 2 stars, 0 releases): matters, time/billing, trust ledgers, e-sign, portal, country packs. GAPS: needs Postgres + Supabase + manual SQL first-run, no releases, no court-rules engine, no LEDES, no intake CRM.
- **Rito** (matheusmongarde/rito, MIT, 192 stars, 10 days old): Brazilian firms only (DataJud/DJEN, WhatsApp, Portuguese) — regional, not a general Clio clone.
- Generic ERPs (ERPNext, Dolibarr) and doc stores (Alfresco, Nextcloud) have no native legal matter management.

## OpenDocket differentiation (why this build is still needed)
- Zero-setup run: single Flask + SQLite app, no Postgres / Node / S3 / Supabase — `pip install -r requirements.txt && python app.py`.
- Full Clio core incl. the pieces the attempts miss: court-rules deadline engine (rule packs), LEDES 1998B export, online payments via Stripe BYOK, ICS calendar export + sync slots, matter budgets, AI drafting (BYOK), Clio CSV import.
- MIT licence (Openfront is MIT too; Litigious/DeedBox/LexNebulis are AGPL/Apache — MIT is the freest for firms to embed).
- Tested offline (pytest) + seeded demo firm, deep-compared feature by feature.
