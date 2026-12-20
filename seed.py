"""OpenDocket demo seed — a small fictional firm so the app can be tried
immediately. All data is invented; no real clients."""
import json
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

from opendocket import db as odb


def seed_all(conn):
    today = date.today()
    # Roles (Clio Signature: custom roles + granular permissions)
    conn.execute("INSERT INTO roles (name, perms) VALUES ('Admin', ?)",
                 (json.dumps({"*": True}),))
    conn.execute("INSERT INTO roles (name, perms) VALUES ('Attorney', ?)",
                 (json.dumps({"matters.manage": True, "billing.manage": True,
                              "trust.view": True, "accounting.view": True,
                              "contacts.manage": True, "portal.manage": True,
                              "settings.manage": False}),))
    conn.execute("INSERT INTO roles (name, perms) VALUES ('Paralegal', ?)",
                 (json.dumps({"matters.manage": True, "billing.manage": False,
                              "trust.view": True, "accounting.view": False,
                              "contacts.manage": True, "portal.manage": True,
                              "settings.manage": False}),))
    conn.execute("INSERT INTO roles (name, perms) VALUES ('Billing Clerk', ?)",
                 (json.dumps({"matters.manage": False, "billing.manage": True,
                              "trust.view": True, "accounting.view": True,
                              "contacts.manage": False, "portal.manage": False,
                              "settings.manage": False}),))
    conn.execute(
        "INSERT INTO users (name, email, password_hash, role_id, created) VALUES (?,?,?,?,?)",
        ("Ava Sharma", "admin@opendocket.local", generate_password_hash("demo1234"), 1,
         odb.now_iso()))
    conn.execute(
        "INSERT INTO users (name, email, password_hash, role_id, created) VALUES (?,?,?,?,?)",
        ("Daniel Okafor", "daniel@opendocket.local", generate_password_hash("demo1234"), 2,
         odb.now_iso()))
    conn.execute(
        "INSERT INTO users (name, email, password_hash, role_id, created) VALUES (?,?,?,?,?)",
        ("Priya Nair", "priya@opendocket.local", generate_password_hash("demo1234"), 3,
         odb.now_iso()))

    for k, v in {
        "firm_name": "Sharma & Okafor LLP",
        "firm_email": "hello@sharmaokafor.example",
        "firm_phone": "+1 (212) 555-0148",
        "currency": "USD",
        "ai_base_url": "https://api.openai.com/v1",
        "ai_model": "gpt-4o-mini",
    }.items():
        conn.execute("INSERT INTO firm_settings (key, value) VALUES (?,?)", (k, v))

    contacts = [
        ("person", "Maria", "Alvarez", "", "maria.alvarez@example.com", "+1 212 555 0101", "48 Greene St, New York, NY"),
        ("person", "James", "Whitfield", "", "j.whitfield@example.com", "+1 415 555 0112", "9 Oak Ave, San Francisco, CA"),
        ("company", "", "", "Northwind Retail Inc", "legal@northwind.example", "+1 312 555 0177", "400 W Madison, Chicago, IL"),
        ("person", "Sofia", "Reyes", "", "sofia.reyes@example.com", "+1 617 555 0133", "12 Beacon St, Boston, MA"),
        ("person", "Robert", "Chen", "", "r.chen@example.com", "+1 206 555 0155", "88 Pine St, Seattle, WA"),
    ]
    cids = []
    for kind, fn, ln, co, em, ph, ad in contacts:
        cur = conn.execute(
            "INSERT INTO contacts (kind, first_name, last_name, company, email, phone,"
            " address, created) VALUES (?,?,?,?,?,?,?,?)",
            (kind, fn, ln, co, em, ph, ad, odb.now_iso()))
        cids.append(cur.lastrowid)

    matters = [
        ("M-0001", "Alvarez v. Meridian Homes — breach of contract", cids[0], "Litigation",
         "open", "Discovery", "hourly", 450, 0, 0, 25000),
        ("M-0002", "Whitfield estate planning — will & trust", cids[1], "Estate Planning",
         "open", "Intake", "flat", 0, 2500, 0, 2500),
        ("M-0003", "Northwind Retail — commercial lease review", cids[2], "Corporate",
         "open", "Negotiation", "hourly", 375, 0, 0, 10000),
        ("M-0004", "Reyes v. City Transit — personal injury", cids[3], "Personal Injury",
         "open", "Discovery", "contingency", 0, 0, 33, 0),
    ]
    mids = []
    for num, title, cid, pa, st, stage, bt, rate, flat, cont, budget in matters:
        cur = conn.execute(
            "INSERT INTO matters (number, title, client_id, practice_area, status, stage,"
            " open_date, billing_type, rate, flat_fee, contingency_pct, budget, attorney,"
            " description, created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (num, title, cid, pa, st, stage, (today - timedelta(days=40)).isoformat(),
             bt, rate, flat, cont, budget, "Ava Sharma",
             "Demo matter — invented data for trying OpenDocket.", odb.now_iso()))
        mids.append(cur.lastrowid)

    conn.execute("INSERT INTO matter_parties (matter_id, contact_id, role) VALUES (?,?,?)",
                 (mids[0], cids[4], "Opposing counsel"))
    conn.execute("INSERT INTO matter_notes (matter_id, user_id, body, created) VALUES (?,?,?,?)",
                 (mids[0], 1, "Discovery responses due — interrogatories served 12 days ago.",
                  odb.now_iso()))

    # Tasks + a template
    conn.execute("INSERT INTO task_templates (name, items) VALUES (?,?)",
                 ("New litigation matter",
                  json.dumps(["Run conflict check", "Send engagement letter",
                              "Open trust ledger", "Calendar Rule 26(f) conference",
                              "Draft initial disclosures"])))
    for mid, title, due in [
        (mids[0], "Review interrogatory responses", today + timedelta(days=4)),
        (mids[0], "Draft motion to compel", today + timedelta(days=9)),
        (mids[2], "Redline lease section 7 (assignment)", today + timedelta(days=2)),
        (mids[3], "Request medical records — St. Mary Hospital", today + timedelta(days=6)),
    ]:
        conn.execute("INSERT INTO tasks (matter_id, title, due, created) VALUES (?,?,?,?)",
                     (mid, title, due.isoformat(), odb.now_iso()))

    # Events + a court-rules deadline (FRCP 33(b)(2): 30 days to answer interrogatories)
    conn.execute("INSERT INTO events (title, matter_id, start, kind, notes) VALUES (?,?,?,?,?)",
                 ("Rule 26(f) conference — Alvarez", mids[0],
                  (today + timedelta(days=7)).isoformat(), "conference", "By phone."))
    conn.execute("INSERT INTO events (title, matter_id, start, kind) VALUES (?,?,?,?)",
                 ("Client meeting — Whitfield estate", mids[1],
                  (today + timedelta(days=3)).isoformat(), "meeting"))

    # Time + expenses (unbilled, so a draft bill can be made)
    for mid, hrs, rate, desc, d in [
        (mids[0], 2.5, 450, "Review discovery responses", 2),
        (mids[0], 1.0, 450, "Client call — settlement authority", 1),
        (mids[2], 3.0, 375, "Lease review — sections 1–9", 3),
        (mids[2], 0.5, 375, "Email — landlord counsel", 1),
    ]:
        conn.execute(
            "INSERT INTO time_entries (matter_id, user_id, date, hours, rate, description)"
            " VALUES (?,?,?,?,?,?)",
            (mid, 1, (today - timedelta(days=d)).isoformat(), hrs, rate, desc))
    conn.execute("INSERT INTO expenses (matter_id, date, amount, category, description)"
                 " VALUES (?,?,?,?,?)",
                 (mids[0], (today - timedelta(days=2)).isoformat(), 85.00,
                  "Filing fees", "Court filing — motion to compel"))

    # Trust: IOLTA account + client retainers
    conn.execute("INSERT INTO trust_accounts (name, bank, balance) VALUES (?,?,?)",
                 ("IOLTA Trust Account", "First National Bank", 0))
    conn.execute("INSERT INTO bank_accounts (name, kind, balance) VALUES (?,?,?)",
                 ("Operating — First National", "operating", 48250.00))
    conn.execute("INSERT INTO bank_accounts (name, kind, balance) VALUES (?,?,?)",
                 ("IOLTA Trust — First National", "trust", 0))
    odb.post_trust_entry(conn, 1, mids[0], cids[0], "receipt", 5000,
                         (today - timedelta(days=30)).isoformat(),
                         "Retainer — Alvarez matter", "RET-001", actor="seed")
    odb.post_trust_entry(conn, 1, mids[2], cids[2], "receipt", 7500,
                         (today - timedelta(days=20)).isoformat(),
                         "Retainer — Northwind lease", "RET-002", actor="seed")

    # Intake: a lead + a form + an appointment
    conn.execute("INSERT INTO intake_forms (name, fields) VALUES (?,?)",
                 ("New client intake",
                  json.dumps(["name", "email", "phone", "practice_area", "notes"])))
    conn.execute(
        "INSERT INTO leads (name, email, phone, source, stage, practice_area, notes, created)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("Elena Petrova", "elena.p@example.com", "+1 646 555 0199", "Google",
         "Consultation", "Family Law", "Divorce consultation requested.", odb.now_iso()))
    conn.execute(
        "INSERT INTO appointments (lead_id, title, start, kind) VALUES (?,?,?,?)",
        (1, "Consultation — Elena Petrova",
         (today + timedelta(days=1)).isoformat(), "consultation"))

    # Portal account for Maria Alvarez
    conn.execute("INSERT INTO portal_users (contact_id, email, password_hash) VALUES (?,?,?)",
                 (cids[0], "maria.alvarez@example.com",
                  generate_password_hash("client1234")))
    conn.execute("INSERT INTO portal_shares (matter_id, contact_id, resource_type, resource_id)"
                 " VALUES (?,?, 'matter', ?)", (mids[0], cids[0], mids[0]))

    # Rate card + a GL opening entry
    conn.execute("INSERT INTO rate_cards (name, rates) VALUES (?,?)",
                 ("Standard 2026",
                  json.dumps({"Partner": 450, "Associate": 325, "Paralegal": 175})))
    conn.execute("INSERT INTO gl_entries (account, kind, amount, date, description)"
                 " VALUES (?,?,?,?,?)",
                 ("Operating cash", "debit", 48250.00, today.isoformat(), "Opening balance"))
    conn.execute("INSERT INTO gl_entries (account, kind, amount, date, description)"
                 " VALUES (?,?,?,?,?)",
                 ("Opening equity", "credit", 48250.00, today.isoformat(), "Opening balance"))
    conn.commit()
