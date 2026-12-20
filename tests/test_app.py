"""OpenDocket offline tests — pytest. No network, no paid keys."""
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as appmod
from opendocket import db as odb
from opendocket import rules as R


@pytest.fixture()
def client(tmp_path):
    db_path = str(tmp_path / "test.db")
    appmod.DB_PATH = db_path
    conn = odb.init_db(db_path)
    from seed import seed_all
    seed_all(conn)
    conn.close()
    appmod.app.config["TESTING"] = True
    with appmod.app.test_client() as c:
        yield c


def login(c):
    return c.post("/login", data={"email": "admin@opendocket.local",
                                  "password": "demo1234"}, follow_redirects=True)


# ---------------------------------------------------------------- court rules
def test_deadline_federal_answer():
    # Fri 18 Dec 2026 + 21 days = Fri 8 Jan 2027 (business day, no extension).
    due, _ = R.compute_deadline(date(2026, 12, 18), "FRCP-12a1")
    assert due == date(2027, 1, 8)


def test_deadline_christmas_rollover():
    # Fri 4 Dec 2026 + 21 days = Fri 25 Dec 2026 (Christmas) -> Mon 28 Dec.
    due, _ = R.compute_deadline(date(2026, 12, 4), "FRCP-12a1")
    assert due == date(2026, 12, 28)


def test_deadline_texas_monday_rule():
    # Service Mon 1 Dec 2026 + 20 days = Mon 21 Dec 2026, already a Monday.
    due, _ = R.compute_deadline(date(2026, 12, 1), "TX-TRCP-99")
    assert due == date(2026, 12, 21) and due.weekday() == 0
    # Service Wed 3 Dec 2026 + 20 = Wed 23 Dec -> next Monday 28 Dec.
    due, _ = R.compute_deadline(date(2026, 12, 3), "TX-TRCP-99")
    assert due == date(2026, 12, 28)


def test_rule_packs_cover_four_jurisdictions():
    juris = {r["jurisdiction"] for r in R.RULES.values()}
    assert {"US Federal", "California", "New York", "Texas"} <= juris
    assert len(R.RULES) >= 15


# ---------------------------------------------------------------- LEDES
def test_ledes_1998b_format():
    inv = {"number": "INV-0001", "client_id": 1, "matter_id": 1, "total": 1125.00,
           "issue_date": "2026-12-20", "notes": ""}
    lines = [{"description": "Review discovery", "qty": 2.5, "rate": 450,
              "amount": 1125.00, "kind": "time", "date": "2026-12-18",
              "utbms_task": "L120", "utbms_activity": "A104"}]
    text = R.ledes_1998b(inv, lines)
    assert text.startswith("LEDES1998B[]\n")
    row = text.strip().split("\n")[1].split("|")
    assert row[1] == "INV-0001" and row[4] == "1125.00"
    assert row[14] == "L120" and row[16] == "A104"  # task + activity codes


# ---------------------------------------------------------------- trust safeguards
def test_trust_negative_blocked(tmp_path):
    db_path = str(tmp_path / "t.db")
    conn = odb.init_db(db_path)
    conn.execute("INSERT INTO trust_accounts (name, bank) VALUES ('IOLTA','Bank')")
    conn.execute("INSERT INTO contacts (first_name, last_name, created) VALUES ('A','B','x')")
    conn.commit()
    odb.post_trust_entry(conn, 1, None, 1, "receipt", 1000, "2026-12-01", "retainer")
    conn.commit()
    with pytest.raises(odb.TrustError):
        odb.post_trust_entry(conn, 1, None, 1, "payment", 1000.01, "2026-12-02", "overdraw")
    conn.close()


def test_three_way_reconciliation_balanced(tmp_path):
    db_path = str(tmp_path / "t.db")
    conn = odb.init_db(db_path)
    conn.execute("INSERT INTO trust_accounts (name, bank) VALUES ('IOLTA','Bank')")
    conn.execute("INSERT INTO contacts (first_name, last_name, created) VALUES ('A','B','x')")
    conn.commit()
    odb.post_trust_entry(conn, 1, None, 1, "receipt", 5000, "2026-12-01", "retainer")
    conn.commit()
    res = odb.three_way_reconciliation(conn, 1, 5000, "2026-12-20")
    assert res["balanced"] is True
    assert res["bank"] == res["ledger"] == res["client_total"] == 5000
    res2 = odb.three_way_reconciliation(conn, 1, 4999, "2026-12-20")
    assert res2["balanced"] is False
    conn.close()


# ---------------------------------------------------------------- app flows
def test_login_and_dashboard(client):
    r = login(client)
    assert r.status_code == 200
    assert b"Firm dashboard" in r.data
    r = client.get("/login")
    assert r.status_code == 200


def test_all_staff_pages_200(client):
    login(client)
    for url in ["/", "/matters", "/matters?view=kanban", "/contacts", "/calendar",
                "/tasks", "/documents", "/time", "/billing", "/trust", "/accounting",
                "/intake", "/reports", "/ai", "/settings", "/audit", "/search?q=Alvarez",
                "/conflicts", "/import", "/documents/template"]:
        r = client.get(url)
        assert r.status_code == 200, url


def test_matter_create_and_detail(client):
    login(client)
    r = client.post("/matters/new", data={
        "title": "Test v. Example — test matter", "client_id": "1",
        "practice_area": "Litigation", "stage": "Intake",
        "billing_type": "hourly", "rate": "400", "budget": "5000"},
        follow_redirects=True)
    assert r.status_code == 200
    assert b"Test v. Example" in r.data
    assert b"M-0005" in r.data


def test_conflict_check_finds_phonetic_match(client):
    login(client)
    # Alvarez is seeded; "Alverez" should match by Soundex.
    r = client.post("/conflicts", data={"name": "Alverez"}, follow_redirects=True)
    assert r.status_code == 200
    assert b"Alvarez" in r.data


def test_deadline_computed_via_ui(client):
    login(client)
    r = client.post("/deadlines/new", data={
        "matter_id": "1", "trigger_date": "2026-12-18", "rule_id": "FRCP-12a1"},
        follow_redirects=True)
    assert r.status_code == 200
    assert b"2027-01-08" in r.data


def test_draft_bill_and_ledes(client):
    login(client)
    r = client.post("/billing/draft", data={"matter_id": "1"}, follow_redirects=True)
    assert r.status_code == 200
    assert b"Draft bill" in r.data
    with appmod.app.app_context():
        inv = appmod.q("SELECT id, number FROM invoices ORDER BY id DESC LIMIT 1", one=True)
    r = client.get("/billing/%d/ledes" % inv["id"])
    assert r.status_code == 200
    assert r.data.decode().startswith("LEDES1998B[]")
    # Approve + issue + pay from trust (seeded retainer $5000 covers it).
    client.post("/billing/%d" % inv["id"], data={"action": "approve"}, follow_redirects=True)
    client.post("/billing/%d" % inv["id"], data={"action": "issue"}, follow_redirects=True)
    r = client.post("/billing/%d" % inv["id"], data={
        "action": "pay", "amount": "100", "method": "card", "from_trust": "on"},
        follow_redirects=True)
    assert r.status_code == 200
    with appmod.app.app_context():
        row = appmod.q("SELECT status, paid FROM invoices WHERE id=?", (inv["id"],), one=True)
    assert row["paid"] == 100


def test_trust_overdraw_blocked_in_ui(client):
    login(client)
    r = client.post("/trust", data={
        "action": "entry", "trust_account_id": "1", "client_id": "1",
        "kind": "payment", "amount": "999999", "description": "too much"},
        follow_redirects=True)
    assert b"would go negative" in r.data


def test_lead_convert_creates_matter(client):
    login(client)
    r = client.post("/intake/1/convert", follow_redirects=True)
    assert r.status_code == 200
    assert b"Elena Petrova" in r.data
    with appmod.app.app_context():
        row = appmod.q("SELECT stage FROM leads WHERE id=1", one=True)
    assert row["stage"] == "Hired"


def test_doc_template_merge(client):
    login(client)
    r = client.post("/documents/template", data={
        "matter_id": "1",
        "template": "Dear {{client_name}}, re {{matter_number}} — {{firm_name}}."},
        follow_redirects=True)
    assert b"Dear Maria Alvarez, re M-0001" in r.data


def test_portal_login_and_home(client):
    r = client.post("/portal/login", data={
        "email": "maria.alvarez@example.com", "password": "client1234"},
        follow_redirects=True)
    assert r.status_code == 200
    assert b"Alvarez v. Meridian Homes" in r.data


def test_api_requires_key_and_accepts_one(client):
    r = client.get("/api/v1/matters")
    assert r.status_code == 401
    from werkzeug.security import generate_password_hash
    conn = odb.connect(appmod.DB_PATH)
    conn.execute("INSERT INTO api_keys (name, key_hash, scopes, created) VALUES (?,?,?,?)",
                 ("test", generate_password_hash("odk_testkey123"), "read", "2026-12-20"))
    conn.commit()
    conn.close()
    r = client.get("/api/v1/matters", headers={"Authorization": "Bearer odk_testkey123"})
    assert r.status_code == 200
    assert "M-0001" in [m["number"] for m in r.get_json()]


def test_ics_export(client):
    login(client)
    r = client.get("/calendar/ics")
    assert r.status_code == 200
    assert b"BEGIN:VCALENDAR" in r.data
    assert b"DEADLINE" in r.data or b"VEVENT" in r.data


def test_csv_export_and_import(client):
    login(client)
    r = client.get("/reports/export/matters")
    assert r.status_code == 200 and b"M-0001" in r.data
    import io as _io
    data = {"kind": "contacts",
            "file": (_io.BytesIO(b"first_name,last_name,email\nTest,User,test@example.com\n"),
                     "c.csv")}
    r = client.post("/import", data=data, content_type="multipart/form-data",
                    follow_redirects=True)
    assert r.status_code == 200
    assert b"1 contacts imported" in r.data


def test_byok_helpers_offline_safe(client):
    login(client)
    with appmod.app.app_context():
        assert appmod._stripe_charge(1000, "USD", "test") is None  # no key set
        assert appmod._send_mail("a@example.com", "s", "b") is False  # no SMTP set


def test_audit_trail_records_actions(client):
    login(client)
    client.post("/conflicts", data={"name": "Nobody"}, follow_redirects=True)
    r = client.get("/audit")
    assert b"conflict.check" in r.data
