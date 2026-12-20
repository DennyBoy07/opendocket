# OpenDocket — free, open-source legal practice management

A free, clean-room, MIT-licensed clone of **Clio** (legal practice management,
$49/user/month, no free plan). Matters, contacts, calendar, time tracking,
billing, trust accounting, documents, client portal and intake CRM — in one
app, with no per-seat pricing and no account needed.

> **Zero-setup:** one Flask + SQLite app. No Postgres, no Node, no S3, no
> Supabase. `pip install -r requirements.txt && python app.py`.

## What it does (Clio core)

- **Matters** — CRUD, auto matter numbers, stages + kanban board, custom fields,
  practice areas, parties & roles, notes, global search
- **Conflict check** — exact + Soundex phonetic matching across all contacts,
  with the matters each match touches; every check is audit-logged
- **Calendar & court-rules engine** — events, deadlines, reminders, and a
  deadline calculator with rule packs for US Federal, California, New York,
  Texas and England & Wales (business-day math, federal holidays, FRCP
  6(a)(1)(C) rollover, Texas Monday rule). ICS export for Google/Outlook
- **Tasks** — assignments, due dates, priorities, reusable task templates
- **Documents** — upload, folders, version history, merge-field templates,
  document automation, e-signature requests with a public signing page + audit
- **Time & billing** — timers/manual entries, expenses, hourly / flat-fee /
  contingency billing, rate cards, matter budgets, pre-bills + approval,
  batch invoicing, payment plans, multi-currency, split bills
- **LEDES 1998B e-billing export** with UTBMS task / activity / expense codes
- **Trust accounting (IOLTA)** — per-client ledgers, receipts/payments/
  transfers, **three-way reconciliation** (bank / ledger / client totals),
  hard block on any client ledger going negative (commingling safeguard),
  apply-trust-to-bill
- **Operating accounting** — general ledger, bank accounts, AR aging
- **Client portal** — clients log in, see matter status, messages, shared
  documents and bills; staff invite clients from any matter
- **Intake CRM (Clio Grow)** — lead pipeline (kanban), public intake forms,
  consultation booking, lead → matter conversion, referral/source tracking
- **Reports & audit** — profitability by matter, productivity by person,
  trust balances, AR; every financial/status action in the audit trail
- **Platform** — custom roles + granular permissions, REST API (key auth),
  webhooks, CSV import/export (Clio export format imports directly)
- **AI assistant (BYOK)** — draft client updates, bill narratives and task
  lists from the matter record; with your own OpenAI-compatible key it uses a
  live model, without one it drafts offline from templates

## Quick start

```sh
pip install -r requirements.txt
python app.py
# open http://127.0.0.1:5000
```

Demo logins (change the passwords in Settings after first sign-in):

| Who | Email | Password |
|---|---|---|
| Staff admin | `admin@opendocket.local` | `demo1234` |
| Attorney | `daniel@opendocket.local` | `demo1234` |
| Paralegal | `priya@opendocket.local` | `demo1234` |
| Client (portal) | `maria.alvarez@example.com` | `client1234` |

The demo firm (Sharma & Okafor LLP) is fictional data for trying the app:
4 matters, 5 contacts, unbilled time ready to draft-bill, $12,500 in trust
retainers, 1 lead in consultation.

## Bring your own key (nothing paid is required)

| Feature | Without a key | With your own key |
|---|---|---|
| AI assistant | Offline drafts from the matter record | Live model via any OpenAI-compatible endpoint |
| Online payments | Record card/ACH manually | Stripe key in Settings → Integrations |
| Calendar sync | ICS export (works today) | Google / Outlook OAuth slot |
| Email | In-app messages only | SMTP settings in Settings → Integrations |
| E-signature provider | Built-in self-sign page + audit | DocuSign etc. via Settings → Integrations |

## Tests

```sh
python -m pytest -q   # 21 tests, offline
```

## Not yet tested — you can test it yourself

- Live Stripe payments with a real Stripe key (the flow is a BYOK slot;
  payments can be recorded manually without one)
- Live Google / Outlook two-way calendar sync (ICS export is tested; the
  OAuth sync needs the firm's own Google/Microsoft account)
- Live email sending via the firm's own SMTP server
- Native mobile apps: the app is a responsive web app (installable PWA);
  there is no App Store / Play Store app
- Legal research over a 1-billion-document corpus (Clio Work): that corpus is
  Clio's closed asset and cannot be matched; the AI slot researches the firm's
  own documents instead

## How it compares

See [COMPARISON.md](COMPARISON.md) for the feature-by-feature comparison
against Clio (62 features) and against the existing free attempts
(Openfront Law Firm, Litigious, LexNebulis, DeedBox). OpenDocket is the only
one that runs with zero setup and covers the court-rules engine, LEDES
e-billing, online-payments slot, matter budgets and Clio import.

## Licence

MIT — see [LICENSE](LICENSE). Clean-room code, no Clio branding, no Clio code.
