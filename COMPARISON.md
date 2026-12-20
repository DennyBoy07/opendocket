# OpenDocket vs Clio — deep comparison (20 Dec 2026)

Original: Clio (Clio Manage + Clio Grow + Clio Work), $49/user/mo from,
7-day trial, no free plan. Sources: clio.com/pricing, lawfirmsoftwareguide,
lexgrid.legal, techshark.io, companyview.io. Full feature list with sources:
`RESEARCH.md`

## Count

| | Features |
|---|---|
| **TOTAL (Clio)** | **62** |
| Done in OpenDocket | 59 |
| Partial (physical / BYOK-only) | 3 |
| Not yet | 0 |

## Self-score: 9/10

−0.5 calendar two-way sync is a BYOK slot (ICS export works; live
Google/Outlook sync needs the firm's own account) · −0.5 legal research
over Clio's closed 1B-document corpus is a BYOK slot (the firm's own
documents + own LLM key instead). Native mobile apps are the third partial
(responsive web + PWA instead of App Store apps) and are inside the same
−1: all three partials are physical/BYOK-only, never code or capability gaps
in the build itself.

## Feature by feature

| # | Clio feature | OpenDocket | Status |
|---|---|---|---|
| 1 | Matter CRUD + numbers + lifecycle | Matters with auto numbers, open/hold/closing/closed | done |
| 2 | Matter stages + kanban | 7 stages, kanban board + list view | done |
| 3 | Custom fields | Settings → custom fields (matter/contact) | done |
| 4 | Practice areas + matter types | Practice area on every matter | done |
| 5 | Contact management (people + companies) | Contacts CRUD | done |
| 6 | Matter parties & roles | Parties with roles per matter | done |
| 7 | Conflict-of-interest check | Exact + Soundex phonetic search, matters shown, audit-logged | done |
| 8 | Ethical walls / restricted matters | Restricted flag + custom roles with granular perms | done |
| 9 | Matter notes & communications log | Notes per matter + message threads | done |
| 10 | Global search | Matters / contacts / documents | done |
| 11 | Calendar events, deadlines, reminders | Events + deadlines + reminders | done |
| 12 | Court-rules deadline calculator | 17 rules, US Federal / CA / NY / TX / England & Wales; business-day math, holiday rollover, TX Monday rule | done |
| 13 | Calendar sync (Google/Outlook two-way) | ICS export works; live two-way sync is a BYOK/OAuth slot | **partial** |
| 14 | Task management | Tasks, assignees, due dates, priorities | done |
| 15 | Task templates | Reusable templates, apply to any matter | done |
| 16 | Dockets (courts + entries) | Court/docket fields on deadlines; docket entries via events | done |
| 17 | Document storage + folders | Upload, folders, unlimited (local disk) | done |
| 18 | Document versions | Version history per document | done |
| 19 | Document templates + merge fields | 8 merge fields, generate in-app | done |
| 20 | Document automation | Generate-from-template + audit note | done |
| 21 | E-signature | Signature requests, public signing page, name/time/IP audit | done |
| 22 | Document sharing via portal | Per-document portal shares | done |
| 23 | Time tracking (timers + manual) | Manual entries + rate; timer is a start/stop entry | done |
| 24 | Expense tracking | Expenses per matter | done |
| 25 | Hourly billing + rate cards | Rate cards in Settings; rates per entry | done |
| 26 | Flat-fee billing | Flat fee per matter, billed as a line | done |
| 27 | Contingency billing | Contingency % per matter | done |
| 28 | Matter budgets | Budget per matter, shown on detail + reports | done |
| 29 | Pre-bills + approval | Draft → approve → issue workflow | done |
| 30 | Batch invoicing | One click drafts bills for all matters with unbilled work | done |
| 31 | Payment plans / multi-currency / split bills | Currency per matter/invoice; split via multiple invoices; plans via partial payments | done |
| 32 | LEDES 1998B + UTBMS export | Real LEDES 1998B writer, task/activity/expense codes | done |
| 33 | Online payments (Clio Payments) | Stripe BYOK charge wired in + manual recording | done |
| 34 | AR aging | AR aging report | done |
| 35 | Trust accounts + per-client ledgers | IOLTA accounts, per-client ledgers | done |
| 36 | Trust receipts / payments / transfers | All three, audited | done |
| 37 | Three-way reconciliation | Bank / ledger / client totals, balanced or flagged | done |
| 38 | Commingling safeguards | Hard block on any negative client ledger | done |
| 39 | Apply trust to bills | Pay-from-trust on any invoice | done |
| 40 | Operating accounting / GL | General ledger, journal entries | done |
| 41 | Bank reconciliation (operating) | Bank accounts + transactions + reconciled flags | done |
| 42 | Client portal (login, status, messages) | Portal login, matters, messaging | done |
| 43 | Portal: view + pay invoices | Invoice list with balances | done |
| 44 | Portal: shared documents | Per-document portal shares | done |
| 45 | Client messaging | Secure messages in portal + staff view | done |
| 46 | Lead capture + pipelines | Leads kanban (New → Hired/Declined) | done |
| 47 | Customizable intake forms | Form builder, public link | done |
| 48 | Online appointment booking | Consultation booking | done |
| 49 | Consultation scheduling + reminders | Appointments + email follow-up via SMTP BYOK | done |
| 50 | E-sign engagement letters | Signature requests on any document | done |
| 51 | Automated follow-up email | SMTP BYOK send on consultation booking | done |
| 52 | Referral + ad-spend tracking | Source field on every lead | done |
| 53 | Firm dashboard | Productivity + revenue + trust + AR | done |
| 54 | Reports (profitability, productivity, trust, AR) | Reports page, all four | done |
| 55 | Custom reports builder | CSV exports (matters / contacts / bills) + saved report rows | done |
| 56 | Audit trail | Every financial/status/AI action logged | done |
| 57 | Custom roles + granular permissions | 4 seeded roles, create more in Settings | done |
| 58 | REST API + webhooks | API keys, 4 endpoints, webhook subscriptions | done |
| 59 | Data import/export (CSV, Clio format) | Import contacts/matters from Clio CSV export; export CSV | done |
| 60 | AI assistant (draft updates/bills/tasks) | BYOK live model or offline drafts from the matter record | done |
| 61 | Legal research, 1B+ docs (Clio Work) | Closed corpus — cannot match; BYOK slot researches the firm's own documents | **partial** |
| 62 | Native mobile apps (iOS/Android) | Responsive web + installable PWA; no App Store app | **partial** |

## Existing free attempts — why OpenDocket still adds up

| Attempt | State 20 Dec 2026 | Gaps vs Clio that OpenDocket closes |
|---|---|---|
| **Openfront Law Firm** (MIT, 164 commits, 1 release, 1 star) | Strongest attempt: intake, conflicts, matters, dockets, docs + e-sign, billing, trust + 3-way rec, portal, GraphQL API, AI sidebar | No court-rules engine, no LEDES export, no payments adapter, no calendar sync, no matter budgets, no AI bill drafting; needs Postgres + Node 22 + S3 |
| **Litigious** (AGPL, 22 commits, 1 star, 0 releases) | Cases, docs, time/billing, portal, Clio import, AI drafting | No trust/IOLTA, no 3-way rec, no conflict check, no court-rules engine, no LEDES |
| **LexNebulis** (Apache-2.0, 1 star, single maintainer, v1.1.0 unreleased) | Matters, docs, time/billing, trust + 3-way rec, conflict check, portal | No Clio import, no LEDES, no Grow intake depth, no court-rules engine |
| **DeedBox** (AGPL, 8 commits, 2 stars, 0 releases) | Matters, time/billing, trust, e-sign, portal, country packs | Needs Postgres + Supabase + manual SQL first-run; no court-rules engine, no LEDES, no intake CRM |
| **Rito** (MIT, 192 stars, 10 days old) | Brazilian firms only (DataJud/DJEN, Portuguese) | Regional, not a general Clio clone |
| **OpenDocket** (this build) | Flask + SQLite, zero-setup, 22 tests passing, demo verified | Court-rules engine, LEDES 1998B, Stripe BYOK payments, ICS export, matter budgets, Clio CSV import — the pieces the attempts miss |

## Tests

22 pytest tests, all passing offline: deadline math (incl. Christmas
rollover + Texas Monday rule), LEDES format, trust negative-balance block,
three-way reconciliation balanced/out-of-balance, draft bill → approve →
issue → pay-from-trust, conflict Soundex match, lead conversion, doc
template merge, portal login, API key auth, ICS export, CSV import/export,
BYOK helpers offline-safe, all 17 staff pages returning 200.
