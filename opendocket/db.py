"""OpenDocket — SQLite data layer.

Zero-setup: one SQLite file, no server, no Postgres. Every money
movement is an append-only, audited row; trust ledgers can never go
negative (the commingling safeguard Clio enforces).
"""
import json
import os
import sqlite3
from datetime import datetime, date

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL, role_id INTEGER,
    active INTEGER DEFAULT 1, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL, perms TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS firm_settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL DEFAULT 'person',
    first_name TEXT, last_name TEXT, company TEXT,
    email TEXT, phone TEXT, address TEXT, notes TEXT,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
    client_id INTEGER, practice_area TEXT, status TEXT DEFAULT 'open',
    stage TEXT DEFAULT 'Intake', open_date TEXT, close_date TEXT,
    description TEXT, attorney TEXT,
    billing_type TEXT DEFAULT 'hourly', rate REAL DEFAULT 0,
    flat_fee REAL DEFAULT 0, contingency_pct REAL DEFAULT 0,
    budget REAL DEFAULT 0, currency TEXT DEFAULT 'USD',
    restricted INTEGER DEFAULT 0, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matter_parties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER NOT NULL, contact_id INTEGER NOT NULL, role TEXT
);
CREATE TABLE IF NOT EXISTS matter_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER NOT NULL, user_id INTEGER, body TEXT NOT NULL,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS custom_fields (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity TEXT NOT NULL, name TEXT NOT NULL, field_type TEXT DEFAULT 'text'
);
CREATE TABLE IF NOT EXISTS custom_values (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity TEXT NOT NULL, entity_id INTEGER NOT NULL,
    field_id INTEGER NOT NULL, value TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, matter_id INTEGER, start TEXT NOT NULL,
    end TEXT, kind TEXT DEFAULT 'event', notes TEXT, reminder_days INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS deadlines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER NOT NULL, title TEXT NOT NULL,
    trigger_date TEXT NOT NULL, rule_id TEXT NOT NULL,
    due_date TEXT NOT NULL, status TEXT DEFAULT 'open', created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER, title TEXT NOT NULL, assignee_id INTEGER,
    due TEXT, status TEXT DEFAULT 'open', priority TEXT DEFAULT 'normal',
    template_id INTEGER, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS task_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, items TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER, name TEXT NOT NULL, folder TEXT DEFAULT 'General',
    version INTEGER DEFAULT 1, content_type TEXT, size INTEGER DEFAULT 0,
    uploaded_by INTEGER, created TEXT NOT NULL, store_path TEXT
);
CREATE TABLE IF NOT EXISTS doc_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER NOT NULL, version INTEGER NOT NULL,
    note TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS signature_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER NOT NULL, signer_contact_id INTEGER NOT NULL,
    status TEXT DEFAULT 'pending', signed_at TEXT, audit TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS time_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER NOT NULL, user_id INTEGER, date TEXT NOT NULL,
    hours REAL NOT NULL, rate REAL NOT NULL, description TEXT,
    billable INTEGER DEFAULT 1, billed INTEGER DEFAULT 0, invoice_id INTEGER
);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER NOT NULL, date TEXT NOT NULL,
    amount REAL NOT NULL, category TEXT, description TEXT,
    billable INTEGER DEFAULT 1, billed INTEGER DEFAULT 0, invoice_id INTEGER
);
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number TEXT UNIQUE NOT NULL, matter_id INTEGER NOT NULL,
    client_id INTEGER, status TEXT DEFAULT 'draft',
    issue_date TEXT, due_date TEXT, currency TEXT DEFAULT 'USD',
    subtotal REAL DEFAULT 0, tax REAL DEFAULT 0, total REAL DEFAULT 0,
    paid REAL DEFAULT 0, notes TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invoice_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL, description TEXT NOT NULL,
    qty REAL DEFAULT 1, rate REAL DEFAULT 0, amount REAL NOT NULL,
    utbms TEXT, kind TEXT DEFAULT 'time'
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER, matter_id INTEGER, amount REAL NOT NULL,
    method TEXT, date TEXT NOT NULL, reference TEXT,
    trust_applied INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS trust_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, bank TEXT, balance REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS trust_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trust_account_id INTEGER NOT NULL, matter_id INTEGER,
    client_id INTEGER, kind TEXT NOT NULL,
    amount REAL NOT NULL, date TEXT NOT NULL,
    description TEXT, ref TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gl_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account TEXT NOT NULL, kind TEXT NOT NULL,
    amount REAL NOT NULL, date TEXT NOT NULL,
    description TEXT, matter_id INTEGER
);
CREATE TABLE IF NOT EXISTS bank_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, kind TEXT DEFAULT 'operating', balance REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bank_txns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bank_account_id INTEGER NOT NULL, date TEXT NOT NULL,
    description TEXT, amount REAL NOT NULL, reconciled INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reconciliations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trust_account_id INTEGER, date TEXT NOT NULL,
    bank_balance REAL, ledger_balance REAL, client_total REAL,
    status TEXT DEFAULT 'balanced', notes TEXT
);
CREATE TABLE IF NOT EXISTS portal_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL, email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS portal_shares (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER NOT NULL, contact_id INTEGER NOT NULL,
    resource_type TEXT NOT NULL, resource_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER NOT NULL, sender_type TEXT NOT NULL,
    sender_id INTEGER, body TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, email TEXT, phone TEXT, source TEXT,
    stage TEXT DEFAULT 'New', practice_area TEXT, notes TEXT,
    created TEXT NOT NULL, converted_matter_id INTEGER
);
CREATE TABLE IF NOT EXISTS intake_forms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, fields TEXT NOT NULL DEFAULT '[]', active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS intake_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    form_id INTEGER NOT NULL, data TEXT NOT NULL DEFAULT '{}',
    created TEXT NOT NULL, lead_id INTEGER
);
CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER, matter_id INTEGER, title TEXT NOT NULL,
    start TEXT NOT NULL, end TEXT, status TEXT DEFAULT 'scheduled',
    kind TEXT DEFAULT 'consultation'
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, kind TEXT NOT NULL,
    params TEXT DEFAULT '{}', created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT, action TEXT NOT NULL, entity TEXT, entity_id INTEGER,
    detail TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, key_hash TEXT NOT NULL, scopes TEXT DEFAULT 'read',
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS webhooks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL, event TEXT NOT NULL, secret TEXT,
    active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS rate_cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, rates TEXT NOT NULL DEFAULT '{}'
);
"""


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path):
    conn = connect(path)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def now_iso():
    return datetime.utcnow().isoformat(timespec="seconds")


def today_iso():
    return date.today().isoformat()


def audit(conn, actor, action, entity, entity_id, detail=""):
    conn.execute(
        "INSERT INTO audit_log (actor, action, entity, entity_id, detail, created)"
        " VALUES (?,?,?,?,?,?)",
        (actor, action, entity, entity_id, detail, now_iso()),
    )


class TrustError(ValueError):
    """Raised when a trust movement would break a safeguard."""


def client_trust_balance(conn, client_id, trust_account_id=None):
    q = "SELECT COALESCE(SUM(amount),0) AS bal FROM trust_entries WHERE client_id=?"
    args = [client_id]
    if trust_account_id:
        q += " AND trust_account_id=?"
        args.append(trust_account_id)
    return conn.execute(q, args).fetchone()["bal"]


def post_trust_entry(conn, trust_account_id, matter_id, client_id, kind,
                     amount, date_str, description, ref="", actor="system"):
    """Post a trust movement. kind: receipt (+) / payment (-) / transfer.
    Hard safeguards: a client ledger can never go below zero, and a
    payment/transfer may never exceed the client's balance."""
    amount = round(float(amount), 2)
    if kind in ("payment", "transfer_out"):
        amount = -abs(amount)
        if client_trust_balance(conn, client_id, trust_account_id) + amount < -0.009:
            raise TrustError(
                "Trust safeguard: client ledger would go negative "
                "(%s would be %.2f)" % (kind, client_trust_balance(conn, client_id, trust_account_id) + amount)
            )
    elif kind in ("receipt", "transfer_in"):
        amount = abs(amount)
    else:
        raise TrustError("Unknown trust kind: %s" % kind)
    cur = conn.execute(
        "INSERT INTO trust_entries (trust_account_id, matter_id, client_id, kind,"
        " amount, date, description, ref, created) VALUES (?,?,?,?,?,?,?,?,?)",
        (trust_account_id, matter_id, client_id, kind, amount, date_str,
         description, ref, now_iso()),
    )
    conn.execute("UPDATE trust_accounts SET balance = balance + ? WHERE id=?",
                 (amount, trust_account_id))
    audit(conn, actor, "trust.%s" % kind, "trust_entry", cur.lastrowid,
          "%s %.2f for client %s" % (kind, amount, client_id))
    return cur.lastrowid


def three_way_reconciliation(conn, trust_account_id, bank_balance, date_str):
    """Compare bank balance vs sum of client ledgers vs trust account balance.
    Returns dict; status 'balanced' only when all three agree to the cent."""
    ledger = conn.execute(
        "SELECT COALESCE(SUM(amount),0) AS s FROM trust_entries WHERE trust_account_id=?",
        (trust_account_id,)).fetchone()["s"]
    client_total = conn.execute(
        "SELECT COALESCE(SUM(bal),0) AS s FROM (SELECT SUM(amount) AS bal"
        " FROM trust_entries WHERE trust_account_id=? GROUP BY client_id)",
        (trust_account_id,)).fetchone()["s"]
    acct = conn.execute("SELECT balance FROM trust_accounts WHERE id=?",
                        (trust_account_id,)).fetchone()
    acct_bal = acct["balance"] if acct else 0.0
    bank_balance = round(float(bank_balance), 2)
    ledger = round(float(ledger), 2)
    client_total = round(float(client_total), 2)
    acct_bal = round(float(acct_bal), 2)
    balanced = (bank_balance == ledger == client_total == acct_bal)
    cur = conn.execute(
        "INSERT INTO reconciliations (trust_account_id, date, bank_balance,"
        " ledger_balance, client_total, status, notes) VALUES (?,?,?,?,?,?,?)",
        (trust_account_id, date_str, bank_balance, ledger, client_total,
         "balanced" if balanced else "out_of_balance",
         "" if balanced else "Bank %.2f / ledger %.2f / clients %.2f / account %.2f"
         % (bank_balance, ledger, client_total, acct_bal)),
    )
    return {"id": cur.lastrowid, "balanced": balanced,
            "bank": bank_balance, "ledger": ledger,
            "client_total": client_total, "account": acct_bal}
