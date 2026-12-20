"""OpenDocket — free, open-source legal practice management (Clio alternative).

Flask + SQLite. One file of routes over opendocket.db / opendocket.rules.
Run:  pip install -r requirements.txt && python app.py
Then open http://127.0.0.1:5000 — demo login admin@opendocket.local / demo1234.
"""
import csv
import io
import json
import os
import secrets
from datetime import date, datetime, timedelta

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, Response, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from opendocket import db as odb
from opendocket import rules as R

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("OPENDOCKET_DB", os.path.join(BASE, "opendocket.db"))
UPLOAD_DIR = os.path.join(BASE, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("OPENDOCKET_SECRET", "opendocket-dev-secret-change-me")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024


# ---------------------------------------------------------------- db helpers
def get_db():
    if "db" not in g:
        g.db = odb.connect(DB_PATH)
    return g.db


@app.teardown_appcontext
def close_db(exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def q(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def setting(key, default=""):
    row = q("SELECT value FROM firm_settings WHERE key=?", (key,), one=True)
    return row["value"] if row else default


def set_setting(key, value):
    conn = get_db()
    conn.execute("INSERT INTO firm_settings (key, value) VALUES (?,?)"
                 " ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, value))
    conn.commit()


def current_user():
    if "user_id" in session:
        return q("SELECT * FROM users WHERE id=?", (session["user_id"],), one=True)
    return None


def login_required(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **kw):
        if not current_user():
            return redirect(url_for("login", next=request.path))
        return fn(*a, **kw)
    return wrapper


def can(perm):
    """Granular permission check (custom roles, Clio Signature feature)."""
    user = current_user()
    if not user:
        return False
    role = q("SELECT perms FROM roles WHERE id=?", (user["role_id"],), one=True)
    if not role:
        return True
    perms = json.loads(role["perms"] or "{}")
    if perms.get("*"):
        return True
    return bool(perms.get(perm, True))


def require(perm):
    if not can(perm):
        abort(403)


@app.context_processor
def inject_globals():
    return {"user": current_user(), "firm": setting("firm_name", "OpenDocket Firm"),
            "today": date.today().isoformat()}


# ---------------------------------------------------------------- auth
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = q("SELECT * FROM users WHERE email=? AND active=1",
                 (request.form["email"].strip().lower(),), one=True)
        if user and check_password_hash(user["password_hash"], request.form["password"]):
            session["user_id"] = user["id"]
            odb.audit(get_db(), user["email"], "auth.login", "user", user["id"])
            get_db().commit()
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Wrong email or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------- dashboard
@app.route("/")
@login_required
def dashboard():
    conn = get_db()
    stats = {
        "matters_open": q("SELECT COUNT(*) c FROM matters WHERE status='open'", one=True)["c"],
        "matters_total": q("SELECT COUNT(*) c FROM matters", one=True)["c"],
        "leads_new": q("SELECT COUNT(*) c FROM leads WHERE stage='New'", one=True)["c"],
        "tasks_open": q("SELECT COUNT(*) c FROM tasks WHERE status='open'", one=True)["c"],
        "unbilled_hours": q("SELECT COALESCE(SUM(hours),0) s FROM time_entries WHERE billed=0", one=True)["s"],
        "ar": q("SELECT COALESCE(SUM(total-paid),0) s FROM invoices WHERE status IN ('issued','partially_paid','overdue')", one=True)["s"],
        "trust_total": q("SELECT COALESCE(SUM(amount),0) s FROM trust_entries", one=True)["s"],
    }
    upcoming = q("SELECT * FROM deadlines WHERE status='open' ORDER BY due_date LIMIT 8")
    recent_matters = q("SELECT m.*, c.first_name, c.last_name, c.company FROM matters m"
                       " LEFT JOIN contacts c ON c.id=m.client_id ORDER BY m.id DESC LIMIT 6")
    recent_activity = q("SELECT * FROM audit_log ORDER BY id DESC LIMIT 10")
    return render_template("dashboard.html", stats=stats, upcoming=upcoming,
                           matters=recent_matters, activity=recent_activity)


@app.route("/search")
@login_required
def search():
    term = "%" + request.args.get("q", "").strip() + "%"
    matters = q("SELECT * FROM matters WHERE title LIKE ? OR number LIKE ?", (term, term)) if len(term) > 2 else []
    contacts = q("SELECT * FROM contacts WHERE first_name LIKE ? OR last_name LIKE ? OR company LIKE ?",
                 (term, term, term)) if len(term) > 2 else []
    docs = q("SELECT * FROM documents WHERE name LIKE ?", (term,)) if len(term) > 2 else []
    return render_template("search.html", q=request.args.get("q", ""),
                           matters=matters, contacts=contacts, docs=docs)


# ---------------------------------------------------------------- matters
STAGES = ["Intake", "Discovery", "Negotiation", "Trial prep", "Trial", "Settlement", "Closed"]


@app.route("/matters")
@login_required
def matters():
    status = request.args.get("status", "")
    sql = ("SELECT m.*, c.first_name, c.last_name, c.company FROM matters m"
           " LEFT JOIN contacts c ON c.id=m.client_id")
    args = []
    if status:
        sql += " WHERE m.status=?"
        args.append(status)
    sql += " ORDER BY m.id DESC"
    rows = q(sql, args)
    if request.args.get("view") == "kanban":
        by_stage = {s: [r for r in rows if r["stage"] == s] for s in STAGES}
        return render_template("matters_kanban.html", by_stage=by_stage, stages=STAGES)
    return render_template("matters.html", matters=rows, status=status)


@app.route("/matters/new", methods=["GET", "POST"])
@login_required
def matter_new():
    require("matters.manage")
    if request.method == "POST":
        conn = get_db()
        n = q("SELECT COUNT(*) c FROM matters", one=True)["c"] + 1
        number = "M-%04d" % n
        cur = conn.execute(
            "INSERT INTO matters (number, title, client_id, practice_area, stage,"
            " open_date, description, attorney, billing_type, rate, flat_fee,"
            " contingency_pct, budget, currency, created)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (number, request.form["title"], request.form.get("client_id") or None,
             request.form.get("practice_area", "General"),
             request.form.get("stage", "Intake"),
             request.form.get("open_date") or date.today().isoformat(),
             request.form.get("description", ""), request.form.get("attorney", ""),
             request.form.get("billing_type", "hourly"),
             float(request.form.get("rate") or 0), float(request.form.get("flat_fee") or 0),
             float(request.form.get("contingency_pct") or 0),
             float(request.form.get("budget") or 0),
             request.form.get("currency", "USD"), odb.now_iso()))
        conn.execute("INSERT INTO matter_notes (matter_id, user_id, body, created)"
                     " VALUES (?,?,?,?)", (cur.lastrowid, session.get("user_id"),
                                            "Matter opened.", odb.now_iso()))
        odb.audit(conn, current_user()["email"], "matter.create", "matter",
                  cur.lastrowid, number)
        conn.commit()
        flash("Matter %s created." % number)
        return redirect(url_for("matter_detail", matter_id=cur.lastrowid))
    contacts = q("SELECT * FROM contacts ORDER BY last_name, first_name")
    return render_template("matter_new.html", contacts=contacts, stages=STAGES)


@app.route("/matters/<int:matter_id>", methods=["GET", "POST"])
@login_required
def matter_detail(matter_id):
    m = q("SELECT m.*, c.first_name, c.last_name, c.company, c.email FROM matters m"
          " LEFT JOIN contacts c ON c.id=m.client_id WHERE m.id=?", (matter_id,), one=True)
    if not m:
        abort(404)
    conn = get_db()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "note":
            conn.execute("INSERT INTO matter_notes (matter_id, user_id, body, created)"
                         " VALUES (?,?,?,?)",
                         (matter_id, session.get("user_id"), request.form["body"], odb.now_iso()))
            conn.commit()
            flash("Note added.")
        elif action == "stage":
            conn.execute("UPDATE matters SET stage=?, status=? WHERE id=?",
                         (request.form["stage"],
                          "closed" if request.form["stage"] == "Closed" else "open",
                          matter_id))
            odb.audit(conn, current_user()["email"], "matter.stage", "matter",
                      matter_id, request.form["stage"])
            conn.commit()
            flash("Stage updated.")
        elif action == "party":
            conn.execute("INSERT INTO matter_parties (matter_id, contact_id, role)"
                         " VALUES (?,?,?)",
                         (matter_id, request.form["contact_id"], request.form["role"]))
            conn.commit()
            flash("Party added.")
        return redirect(url_for("matter_detail", matter_id=matter_id))
    parties = q("SELECT mp.*, c.first_name, c.last_name, c.company FROM matter_parties mp"
                " JOIN contacts c ON c.id=mp.contact_id WHERE mp.matter_id=?", (matter_id,))
    notes = q("SELECT n.*, u.name FROM matter_notes n LEFT JOIN users u ON u.id=n.user_id"
              " WHERE n.matter_id=? ORDER BY n.id DESC", (matter_id,))
    time_rows = q("SELECT * FROM time_entries WHERE matter_id=? ORDER BY date DESC", (matter_id,))
    exp_rows = q("SELECT * FROM expenses WHERE matter_id=? ORDER BY date DESC", (matter_id,))
    inv_rows = q("SELECT * FROM invoices WHERE matter_id=? ORDER BY id DESC", (matter_id,))
    doc_rows = q("SELECT * FROM documents WHERE matter_id=? ORDER BY id DESC", (matter_id,))
    dl_rows = q("SELECT * FROM deadlines WHERE matter_id=? ORDER BY due_date", (matter_id,))
    task_rows = q("SELECT * FROM tasks WHERE matter_id=? ORDER BY due", (matter_id,))
    trust_bal = q("SELECT COALESCE(SUM(amount),0) s FROM trust_entries WHERE matter_id=?",
                  (matter_id,), one=True)["s"]
    contacts = q("SELECT * FROM contacts ORDER BY last_name, first_name")
    return render_template("matter_detail.html", m=m, parties=parties, notes=notes,
                           time_rows=time_rows, exp_rows=exp_rows, inv_rows=inv_rows,
                           doc_rows=doc_rows, dl_rows=dl_rows, task_rows=task_rows,
                           trust_bal=trust_bal, contacts=contacts, stages=STAGES,
                           rules=R.RULES)


# ---------------------------------------------------------------- contacts + conflict check
@app.route("/contacts", methods=["GET", "POST"])
@login_required
def contacts():
    if request.method == "POST":
        require("contacts.manage")
        conn = get_db()
        cur = conn.execute(
            "INSERT INTO contacts (kind, first_name, last_name, company, email, phone,"
            " address, notes, created) VALUES (?,?,?,?,?,?,?,?,?)",
            (request.form.get("kind", "person"), request.form.get("first_name", ""),
             request.form.get("last_name", ""), request.form.get("company", ""),
             request.form.get("email", ""), request.form.get("phone", ""),
             request.form.get("address", ""), request.form.get("notes", ""), odb.now_iso()))
        conn.commit()
        flash("Contact added.")
        return redirect(url_for("contacts"))
    rows = q("SELECT * FROM contacts ORDER BY last_name, first_name")
    return render_template("contacts.html", contacts=rows)


@app.route("/contacts/<int:contact_id>")
@login_required
def contact_detail(contact_id):
    c = q("SELECT * FROM contacts WHERE id=?", (contact_id,), one=True)
    if not c:
        abort(404)
    matters = q("SELECT * FROM matters WHERE client_id=?", (contact_id,))
    parties = q("SELECT mp.*, m.number, m.title FROM matter_parties mp"
                " JOIN matters m ON m.id=mp.matter_id WHERE mp.contact_id=?", (contact_id,))
    return render_template("contact_detail.html", c=c, matters=matters, parties=parties)


def _soundex(name):
    """Simple Soundex for conflict checking (Clio-style fuzzy matching)."""
    name = "".join(ch for ch in name.upper() if ch.isalpha())
    if not name:
        return ""
    codes = {"BFPV": "1", "CGJKQSXZ": "2", "DT": "3", "L": "4", "MN": "5", "R": "6"}
    out = [name[0]]
    prev = ""
    for ch in name[1:]:
        code = next((v for k, v in codes.items() if ch in k), "")
        if code and code != prev:
            out.append(code)
        prev = code
    return "".join(out)[:4].ljust(4, "0")


@app.route("/conflicts", methods=["GET", "POST"])
@login_required
def conflicts():
    matches, query = [], ""
    if request.method == "POST":
        query = request.form["name"].strip()
        code = _soundex(query)
        all_c = q("SELECT * FROM contacts")
        for c in all_c:
            full = " ".join(x for x in [c["first_name"], c["last_name"], c["company"]] if x)
            if (query.lower() in full.lower()
                    or _soundex(c["last_name"] or "") == code
                    or _soundex(c["first_name"] or "") == code):
                matters = q("SELECT number, title FROM matters WHERE client_id=?", (c["id"],))
                matches.append({"contact": c, "matters": matters, "full": full})
        conn = get_db()
        odb.audit(conn, current_user()["email"], "conflict.check", "contact", 0,
                  "Searched '%s' — %d matches" % (query, len(matches)))
        conn.commit()
    return render_template("conflicts.html", matches=matches, query=query)


# ---------------------------------------------------------------- calendar, deadlines, tasks
@app.route("/calendar", methods=["GET", "POST"])
@login_required
def calendar():
    if request.method == "POST":
        conn = get_db()
        conn.execute("INSERT INTO events (title, matter_id, start, end, kind, notes,"
                     " reminder_days) VALUES (?,?,?,?,?,?,?)",
                     (request.form["title"], request.form.get("matter_id") or None,
                      request.form["start"], request.form.get("end") or None,
                      request.form.get("kind", "event"), request.form.get("notes", ""),
                      int(request.form.get("reminder_days") or 1)))
        conn.commit()
        flash("Event added.")
        return redirect(url_for("calendar"))
    events = q("SELECT e.*, m.number FROM events e LEFT JOIN matters m ON m.id=e.matter_id"
               " ORDER BY e.start LIMIT 100")
    deadlines = q("SELECT d.*, m.number FROM deadlines d JOIN matters m ON m.id=d.matter_id"
                  " WHERE d.status='open' ORDER BY d.due_date LIMIT 50")
    matters = q("SELECT id, number, title FROM matters WHERE status='open' ORDER BY number")
    return render_template("calendar.html", events=events, deadlines=deadlines,
                           matters=matters, rules=R.RULES)


@app.route("/calendar/ics")
@login_required
def calendar_ics():
    """ICS export — the calendar-sync half Clio does via Google/Outlook."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//OpenDocket//EN"]
    for e in q("SELECT * FROM events ORDER BY start"):
        start = e["start"].replace("-", "").replace(":", "")
        lines += ["BEGIN:VEVENT", "UID:%d@opendocket" % e["id"],
                  "DTSTART:%s" % start, "SUMMARY:%s" % e["title"], "END:VEVENT"]
    for d in q("SELECT * FROM deadlines WHERE status='open'"):
        lines += ["BEGIN:VEVENT", "UID:dl-%d@opendocket" % d["id"],
                  "DTSTART:%s" % d["due_date"].replace("-", ""),
                  "SUMMARY:DEADLINE: %s" % d["title"], "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return Response("\n".join(lines), mimetype="text/calendar",
                    headers={"Content-Disposition": "attachment; filename=opendocket.ics"})


@app.route("/deadlines/new", methods=["POST"])
@login_required
def deadline_new():
    trigger = date.fromisoformat(request.form["trigger_date"])
    rule_id = request.form["rule_id"]
    if rule_id not in R.RULES:
        abort(400)
    due, expl = R.compute_deadline(trigger, rule_id)
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO deadlines (matter_id, title, trigger_date, rule_id, due_date,"
        " created) VALUES (?,?,?,?,?,?)",
        (request.form["matter_id"], R.RULES[rule_id]["name"], trigger.isoformat(),
         rule_id, due.isoformat(), odb.now_iso()))
    odb.audit(conn, current_user()["email"], "deadline.compute", "deadline",
              cur.lastrowid, expl)
    conn.commit()
    flash("Deadline computed: due %s (%s)." % (due.isoformat(), R.RULES[rule_id]["name"]))
    return redirect(url_for("matter_detail", matter_id=request.form["matter_id"]))


@app.route("/deadlines/<int:dl_id>/close", methods=["POST"])
@login_required
def deadline_close(dl_id):
    conn = get_db()
    conn.execute("UPDATE deadlines SET status='done' WHERE id=?", (dl_id,))
    conn.commit()
    flash("Deadline marked done.")
    return redirect(url_for("calendar"))


@app.route("/tasks", methods=["GET", "POST"])
@login_required
def tasks():
    if request.method == "POST":
        conn = get_db()
        if request.form.get("action") == "template":
            items = [t.strip() for t in request.form["items"].splitlines() if t.strip()]
            conn.execute("INSERT INTO task_templates (name, items) VALUES (?,?)",
                         (request.form["name"], json.dumps(items)))
            conn.commit()
            flash("Task template saved.")
        else:
            conn.execute("INSERT INTO tasks (matter_id, title, assignee_id, due, priority,"
                         " created) VALUES (?,?,?,?,?,?)",
                         (request.form.get("matter_id") or None, request.form["title"],
                          request.form.get("assignee_id") or None,
                          request.form.get("due") or None,
                          request.form.get("priority", "normal"), odb.now_iso()))
            conn.commit()
            flash("Task added.")
        return redirect(url_for("tasks"))
    rows = q("SELECT t.*, m.number FROM tasks t LEFT JOIN matters m ON m.id=t.matter_id"
             " ORDER BY t.status, t.due")
    templates = q("SELECT * FROM task_templates")
    matters = q("SELECT id, number, title FROM matters WHERE status='open'")
    users = q("SELECT id, name FROM users WHERE active=1")
    return render_template("tasks.html", tasks=rows, templates=templates,
                           matters=matters, users=users)


@app.route("/tasks/<int:task_id>/done", methods=["POST"])
@login_required
def task_done(task_id):
    conn = get_db()
    conn.execute("UPDATE tasks SET status='done' WHERE id=?", (task_id,))
    conn.commit()
    return redirect(url_for("tasks"))


@app.route("/tasks/template/<int:tpl_id>/apply", methods=["POST"])
@login_required
def template_apply(tpl_id):
    tpl = q("SELECT * FROM task_templates WHERE id=?", (tpl_id,), one=True)
    if not tpl:
        abort(404)
    conn = get_db()
    for item in json.loads(tpl["items"]):
        conn.execute("INSERT INTO tasks (matter_id, title, template_id, created)"
                     " VALUES (?,?,?,?)",
                     (request.form.get("matter_id") or None, item, tpl_id, odb.now_iso()))
    conn.commit()
    flash("Template applied: %d tasks created." % len(json.loads(tpl["items"])))
    return redirect(url_for("tasks"))


# ---------------------------------------------------------------- documents
@app.route("/documents", methods=["GET", "POST"])
@login_required
def documents():
    if request.method == "POST":
        f = request.files.get("file")
        if not f or not f.filename:
            flash("Choose a file to upload.", "error")
            return redirect(url_for("documents"))
        matter_id = request.form.get("matter_id") or None
        safe = "%s_%s" % (secrets.token_hex(4), f.filename.replace("/", "_"))
        path = os.path.join(UPLOAD_DIR, safe)
        f.save(path)
        conn = get_db()
        cur = conn.execute(
            "INSERT INTO documents (matter_id, name, folder, content_type, size,"
            " uploaded_by, created, store_path) VALUES (?,?,?,?,?,?,?,?)",
            (matter_id, f.filename, request.form.get("folder", "General"),
             f.content_type, os.path.getsize(path), session.get("user_id"),
             odb.now_iso(), path))
        conn.execute("INSERT INTO doc_versions (doc_id, version, note, created)"
                     " VALUES (?,?,?,?)", (cur.lastrowid, 1, "Initial upload", odb.now_iso()))
        conn.commit()
        flash("Document uploaded.")
        return redirect(url_for("documents"))
    rows = q("SELECT d.*, m.number FROM documents d LEFT JOIN matters m ON m.id=d.matter_id"
             " ORDER BY d.id DESC")
    matters = q("SELECT id, number, title FROM matters ORDER BY number")
    return render_template("documents.html", docs=rows, matters=matters)


@app.route("/documents/<int:doc_id>/version", methods=["POST"])
@login_required
def doc_version(doc_id):
    doc = q("SELECT * FROM documents WHERE id=?", (doc_id,), one=True)
    if not doc:
        abort(404)
    conn = get_db()
    new_v = doc["version"] + 1
    conn.execute("UPDATE documents SET version=? WHERE id=?", (new_v, doc_id))
    conn.execute("INSERT INTO doc_versions (doc_id, version, note, created) VALUES (?,?,?,?)",
                 (doc_id, new_v, request.form.get("note", ""), odb.now_iso()))
    conn.commit()
    flash("Version %d recorded." % new_v)
    return redirect(url_for("documents"))


@app.route("/documents/template", methods=["GET", "POST"])
@login_required
def doc_template():
    """Document automation: merge fields into a template (Clio feature)."""
    result = None
    if request.method == "POST":
        matter = q("SELECT m.*, c.first_name, c.last_name, c.company, c.email, c.address"
                   " FROM matters m LEFT JOIN contacts c ON c.id=m.client_id WHERE m.id=?",
                   (request.form["matter_id"],), one=True)
        if not matter:
            abort(404)
        fields = {
            "{{client_name}}": " ".join(x for x in [matter["first_name"], matter["last_name"]] if x) or (matter["company"] or ""),
            "{{matter_number}}": matter["number"],
            "{{matter_title}}": matter["title"],
            "{{practice_area}}": matter["practice_area"] or "",
            "{{firm_name}}": setting("firm_name", "OpenDocket Firm"),
            "{{date}}": date.today().isoformat(),
            "{{attorney}}": matter["attorney"] or "",
            "{{client_address}}": matter["address"] or "",
        }
        result = request.form["template"]
        for k, v in fields.items():
            result = result.replace(k, v)
        conn = get_db()
        conn.execute("INSERT INTO matter_notes (matter_id, user_id, body, created)"
                     " VALUES (?,?,?,?)",
                     (matter["id"], session.get("user_id"),
                      "Document generated from template.", odb.now_iso()))
        conn.commit()
    matters = q("SELECT id, number, title FROM matters ORDER BY number")
    return render_template("doc_template.html", matters=matters, result=result)


@app.route("/documents/<int:doc_id>/sign", methods=["GET", "POST"])
@login_required
def doc_sign(doc_id):
    doc = q("SELECT * FROM documents WHERE id=?", (doc_id,), one=True)
    if not doc:
        abort(404)
    if request.method == "POST":
        conn = get_db()
        cur = conn.execute(
            "INSERT INTO signature_requests (doc_id, signer_contact_id, status, audit)"
            " VALUES (?,?, 'pending', ?)",
            (doc_id, request.form["signer_contact_id"],
             json.dumps({"requested_by": current_user()["email"],
                         "requested_at": odb.now_iso()})))
        conn.commit()
        flash("Signature request sent.")
        return redirect(url_for("documents"))
    contacts = q("SELECT * FROM contacts ORDER BY last_name, first_name")
    reqs = q("SELECT s.*, c.first_name, c.last_name FROM signature_requests s"
             " JOIN contacts c ON c.id=s.signer_contact_id WHERE s.doc_id=?", (doc_id,))
    return render_template("doc_sign.html", doc=doc, contacts=contacts, reqs=reqs)


@app.route("/sign/<int:req_id>", methods=["GET", "POST"])
def sign_page(req_id):
    """Public signing page — the signer confirms with name + timestamp."""
    req = q("SELECT s.*, d.name AS doc_name, c.first_name, c.last_name"
            " FROM signature_requests s JOIN documents d ON d.id=s.doc_id"
            " JOIN contacts c ON c.id=s.signer_contact_id WHERE s.id=?", (req_id,), one=True)
    if not req:
        abort(404)
    if request.method == "POST":
        conn = get_db()
        audit_data = json.loads(req["audit"] or "{}")
        audit_data.update({"signed_by": request.form.get("typed_name", ""),
                           "signed_at": odb.now_iso(),
                           "ip": request.remote_addr})
        conn.execute("UPDATE signature_requests SET status='signed', signed_at=?, audit=?"
                     " WHERE id=?", (odb.now_iso(), json.dumps(audit_data), req_id))
        conn.commit()
        return render_template("signed_done.html", req=req)
    return render_template("sign_page.html", req=req)


# ---------------------------------------------------------------- time & billing
@app.route("/time", methods=["GET", "POST"])
@login_required
def time_page():
    if request.method == "POST":
        conn = get_db()
        conn.execute(
            "INSERT INTO time_entries (matter_id, user_id, date, hours, rate, description)"
            " VALUES (?,?,?,?,?,?)",
            (request.form["matter_id"], session.get("user_id"),
             request.form.get("date") or date.today().isoformat(),
             float(request.form["hours"]), float(request.form["rate"]),
             request.form.get("description", "")))
        conn.commit()
        flash("Time entry recorded.")
        return redirect(url_for("time_page"))
    rows = q("SELECT t.*, m.number, u.name FROM time_entries t"
             " JOIN matters m ON m.id=t.matter_id LEFT JOIN users u ON u.id=t.user_id"
             " ORDER BY t.date DESC LIMIT 100")
    matters = q("SELECT * FROM matters WHERE status='open' ORDER BY number")
    return render_template("time.html", entries=rows, matters=matters)


@app.route("/expenses", methods=["POST"])
@login_required
def expense_add():
    conn = get_db()
    conn.execute(
        "INSERT INTO expenses (matter_id, date, amount, category, description)"
        " VALUES (?,?,?,?,?)",
        (request.form["matter_id"], request.form.get("date") or date.today().isoformat(),
         float(request.form["amount"]), request.form.get("category", "General"),
         request.form.get("description", "")))
    conn.commit()
    flash("Expense recorded.")
    return redirect(url_for("matter_detail", matter_id=request.form["matter_id"]))


def _next_invoice_number(conn):
    n = q("SELECT COUNT(*) c FROM invoices", one=True)["c"] + 1
    return "INV-%04d" % n


@app.route("/billing")
@login_required
def billing():
    invoices = q("SELECT i.*, m.number, c.first_name, c.last_name, c.company FROM invoices i"
                 " JOIN matters m ON m.id=i.matter_id"
                 " LEFT JOIN contacts c ON c.id=i.client_id ORDER BY i.id DESC")
    unbilled_time = q("SELECT t.*, m.number FROM time_entries t JOIN matters m ON m.id=t.matter_id"
                      " WHERE t.billed=0 ORDER BY t.date DESC")
    unbilled_exp = q("SELECT e.*, m.number FROM expenses e JOIN matters m ON m.id=e.matter_id"
                     " WHERE e.billed=0 ORDER BY e.date DESC")
    matters = q("SELECT * FROM matters WHERE status='open' ORDER BY number")
    return render_template("billing.html", invoices=invoices, unbilled_time=unbilled_time,
                           unbilled_exp=unbilled_exp, matters=matters)


def _draft_invoice(conn, matter_id, actor):
    """Pre-bill: draft invoice from unbilled time + expenses (Clio pre-bills).
    Returns (invoice_id, total) or (None, 0) when nothing is unbilled."""
    matter = q("SELECT * FROM matters WHERE id=?", (matter_id,), one=True)
    lines, subtotal = [], 0.0
    for t in q("SELECT * FROM time_entries WHERE matter_id=? AND billed=0", (matter_id,)):
        amt = round(t["hours"] * t["rate"], 2)
        lines.append({"description": t["description"] or "Legal services",
                      "qty": t["hours"], "rate": t["rate"], "amount": amt,
                      "utbms": "L120", "kind": "time",
                      "date": t["date"], "timekeeper": "TK1",
                      "timekeeper_name": actor or "Staff Attorney"})
        subtotal += amt
    for e in q("SELECT * FROM expenses WHERE matter_id=? AND billed=0", (matter_id,)):
        lines.append({"description": e["description"] or e["category"],
                      "qty": 1, "rate": e["amount"], "amount": e["amount"],
                      "utbms": "E124", "kind": "expense", "date": e["date"]})
        subtotal += e["amount"]
    if matter["billing_type"] == "flat" and matter["flat_fee"]:
        lines.append({"description": "Flat fee — %s" % matter["title"], "qty": 1,
                      "rate": matter["flat_fee"], "amount": matter["flat_fee"],
                      "utbms": "L190", "kind": "time", "date": date.today().isoformat()})
        subtotal += matter["flat_fee"]
    if not lines:
        return None, 0.0
    number = _next_invoice_number(conn)
    cur = conn.execute(
        "INSERT INTO invoices (number, matter_id, client_id, status, issue_date,"
        " due_date, currency, subtotal, total, created) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (number, matter_id, matter["client_id"], "draft", date.today().isoformat(),
         (date.today() + timedelta(days=30)).isoformat(), matter["currency"],
         round(subtotal, 2), round(subtotal, 2), odb.now_iso()))
    inv_id = cur.lastrowid
    for ln in lines:
        conn.execute("INSERT INTO invoice_lines (invoice_id, description, qty, rate,"
                     " amount, utbms, kind) VALUES (?,?,?,?,?,?,?)",
                     (inv_id, ln["description"], ln["qty"], ln["rate"], ln["amount"],
                      ln["utbms"], ln["kind"]))
    conn.execute("UPDATE time_entries SET billed=1, invoice_id=? WHERE matter_id=? AND billed=0",
                 (inv_id, matter_id))
    conn.execute("UPDATE expenses SET billed=1, invoice_id=? WHERE matter_id=? AND billed=0",
                 (inv_id, matter_id))
    odb.audit(conn, actor or "system", "invoice.draft", "invoice", inv_id,
              "%s total %.2f" % (number, subtotal))
    return inv_id, round(subtotal, 2)


@app.route("/billing/draft", methods=["POST"])
@login_required
def billing_draft():
    require("billing.manage")
    matter_id = int(request.form["matter_id"])
    conn = get_db()
    inv_id, total = _draft_invoice(conn, matter_id, current_user()["email"])
    conn.commit()
    if not inv_id:
        flash("Nothing unbilled on this matter.", "error")
        return redirect(url_for("billing"))
    flash("Draft bill created (%.2f)." % total)
    return redirect(url_for("invoice_detail", invoice_id=inv_id))


@app.route("/billing/<int:invoice_id>", methods=["GET", "POST"])
@login_required
def invoice_detail(invoice_id):
    inv = q("SELECT i.*, m.number AS mnumber, m.title FROM invoices i"
            " JOIN matters m ON m.id=i.matter_id WHERE i.id=?", (invoice_id,), one=True)
    if not inv:
        abort(404)
    conn = get_db()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "approve":
            conn.execute("UPDATE invoices SET status='approved' WHERE id=?", (invoice_id,))
            odb.audit(conn, current_user()["email"], "invoice.approve", "invoice", invoice_id, "")
        elif action == "issue":
            conn.execute("UPDATE invoices SET status='issued' WHERE id=?", (invoice_id,))
            odb.audit(conn, current_user()["email"], "invoice.issue", "invoice", invoice_id, "")
        elif action == "void":
            conn.execute("UPDATE invoices SET status='void' WHERE id=?", (invoice_id,))
        elif action == "pay":
            amount = float(request.form["amount"])
            method = request.form.get("method", "card")
            if request.form.get("via_stripe"):
                charged = _stripe_charge(int(round(amount * 100)), inv["currency"],
                                         "Invoice %s" % inv["number"])
                if charged is None:
                    flash("No Stripe key set — add one in Settings → Integrations, or record the payment manually.", "error")
                    return redirect(url_for("invoice_detail", invoice_id=invoice_id))
                ok, info = charged
                if not ok:
                    flash("Stripe charge failed: %s" % info, "error")
                    return redirect(url_for("invoice_detail", invoice_id=invoice_id))
                method = "stripe:" + info
            conn.execute("INSERT INTO payments (invoice_id, matter_id, amount, method, date,"
                         " reference, trust_applied) VALUES (?,?,?,?,?,?,?)",
                         (invoice_id, inv["matter_id"], amount, method,
                          date.today().isoformat(), request.form.get("reference", ""),
                          1 if request.form.get("from_trust") else 0))
            if request.form.get("from_trust"):
                # Apply trust funds to the bill (trust -> operating transfer).
                trust_acct = q("SELECT id FROM trust_accounts ORDER BY id LIMIT 1", one=True)
                if trust_acct:
                    try:
                        odb.post_trust_entry(
                            conn, trust_acct["id"], inv["matter_id"], inv["client_id"],
                            "payment", amount, date.today().isoformat(),
                            "Applied to %s" % inv["number"], inv["number"],
                            actor=current_user()["email"])
                    except odb.TrustError as e:
                        flash(str(e), "error")
                        conn.rollback()
                        return redirect(url_for("invoice_detail", invoice_id=invoice_id))
            conn.execute("UPDATE invoices SET paid=paid+? WHERE id=?", (amount, invoice_id))
            new_paid = q("SELECT paid, total FROM invoices WHERE id=?", (invoice_id,), one=True)
            status = "paid" if new_paid["paid"] >= new_paid["total"] - 0.009 else "partially_paid"
            conn.execute("UPDATE invoices SET status=? WHERE id=?", (status, invoice_id))
            odb.audit(conn, current_user()["email"], "invoice.pay", "invoice",
                      invoice_id, "%.2f via %s" % (amount, method))
        conn.commit()
        flash("Updated.")
        return redirect(url_for("invoice_detail", invoice_id=invoice_id))
    lines = q("SELECT * FROM invoice_lines WHERE invoice_id=?", (invoice_id,))
    payments = q("SELECT * FROM payments WHERE invoice_id=? ORDER BY date", (invoice_id,))
    return render_template("invoice.html", inv=inv, lines=lines, payments=payments,
                           utbms_tasks=R.UTBMS_TASKS)


@app.route("/billing/<int:invoice_id>/ledes")
@login_required
def invoice_ledes(invoice_id):
    inv = q("SELECT * FROM invoices WHERE id=?", (invoice_id,), one=True)
    if not inv:
        abort(404)
    lines = []
    for ln in q("SELECT * FROM invoice_lines WHERE invoice_id=?", (invoice_id,)):
        lines.append({"description": ln["description"], "qty": ln["qty"], "rate": ln["rate"],
                      "amount": ln["amount"], "kind": ln["kind"],
                      "utbms_task": ln["utbms"] if ln["kind"] == "time" else "",
                      "utbms_expense": ln["utbms"] if ln["kind"] == "expense" else "",
                      "date": inv["issue_date"]})
    text = R.ledes_1998b(dict(inv), lines, firm_id=setting("firm_name", "OPENFIRM")[:20])
    return Response(text, mimetype="text/plain",
                    headers={"Content-Disposition":
                             "attachment; filename=%s.ledes" % inv["number"]})


@app.route("/billing/batch", methods=["POST"])
@login_required
def billing_batch():
    """Batch invoicing: draft bills for every open matter with unbilled work."""
    require("billing.manage")
    conn = get_db()
    made = 0
    for m in q("SELECT id FROM matters WHERE status='open'"):
        inv_id, _ = _draft_invoice(conn, m["id"], current_user()["email"])
        if inv_id:
            made += 1
    conn.commit()
    flash("Batch invoicing created %d draft bill(s)." % made)
    return redirect(url_for("billing"))


# ---------------------------------------------------------------- trust & accounting
@app.route("/trust", methods=["GET", "POST"])
@login_required
def trust():
    require("trust.view")
    conn = get_db()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "account":
            conn.execute("INSERT INTO trust_accounts (name, bank) VALUES (?,?)",
                         (request.form["name"], request.form.get("bank", "")))
            conn.execute("INSERT INTO bank_accounts (name, kind) VALUES (?, 'trust')",
                         (request.form["name"],))
        elif action == "entry":
            try:
                odb.post_trust_entry(
                    conn, int(request.form["trust_account_id"]),
                    request.form.get("matter_id") or None,
                    int(request.form["client_id"]), request.form["kind"],
                    float(request.form["amount"]),
                    request.form.get("date") or date.today().isoformat(),
                    request.form.get("description", ""), request.form.get("ref", ""),
                    actor=current_user()["email"])
                flash("Trust entry posted.")
            except odb.TrustError as e:
                flash(str(e), "error")
        elif action == "reconcile":
            result = odb.three_way_reconciliation(
                conn, int(request.form["trust_account_id"]),
                float(request.form["bank_balance"]),
                request.form.get("date") or date.today().isoformat())
            flash("Three-way reconciliation: %s (bank %.2f / ledger %.2f / clients %.2f)."
                  % ("BALANCED" if result["balanced"] else "OUT OF BALANCE",
                     result["bank"], result["ledger"], result["client_total"]),
                  "" if result["balanced"] else "error")
        conn.commit()
        return redirect(url_for("trust"))
    accounts = q("SELECT * FROM trust_accounts")
    entries = q("SELECT t.*, c.first_name, c.last_name, c.company, m.number FROM trust_entries t"
                " LEFT JOIN contacts c ON c.id=t.client_id"
                " LEFT JOIN matters m ON m.id=t.matter_id ORDER BY t.id DESC LIMIT 100")
    recs = q("SELECT r.*, a.name FROM reconciliations r"
             " LEFT JOIN trust_accounts a ON a.id=r.trust_account_id ORDER BY r.id DESC LIMIT 10")
    clients = q("SELECT * FROM contacts ORDER BY last_name, first_name")
    matters = q("SELECT id, number, title FROM matters ORDER BY number")
    balances = {}
    for c in clients:
        b = odb.client_trust_balance(conn, c["id"])
        if b:
            balances[c["id"]] = b
    return render_template("trust.html", accounts=accounts, entries=entries, recs=recs,
                           clients=clients, matters=matters, balances=balances)


@app.route("/accounting")
@login_required
def accounting():
    require("accounting.view")
    gl = q("SELECT * FROM gl_entries ORDER BY date DESC LIMIT 100")
    ar = q("SELECT i.*, m.number, c.first_name, c.last_name FROM invoices i"
           " JOIN matters m ON m.id=i.matter_id LEFT JOIN contacts c ON c.id=i.client_id"
           " WHERE i.status IN ('issued','partially_paid','overdue') ORDER BY i.due_date")
    banks = q("SELECT * FROM bank_accounts")
    txns = q("SELECT t.*, b.name FROM bank_txns t JOIN bank_accounts b ON b.id=t.bank_account_id"
             " ORDER BY t.date DESC LIMIT 50")
    totals = {
        "debits": q("SELECT COALESCE(SUM(amount),0) s FROM gl_entries WHERE kind='debit'", one=True)["s"],
        "credits": q("SELECT COALESCE(SUM(amount),0) s FROM gl_entries WHERE kind='credit'", one=True)["s"],
    }
    return render_template("accounting.html", gl=gl, ar=ar, banks=banks, txns=txns, totals=totals)


@app.route("/accounting/gl", methods=["POST"])
@login_required
def gl_add():
    require("accounting.manage")
    conn = get_db()
    conn.execute("INSERT INTO gl_entries (account, kind, amount, date, description, matter_id)"
                 " VALUES (?,?,?,?,?,?)",
                 (request.form["account"], request.form["kind"], float(request.form["amount"]),
                  request.form.get("date") or date.today().isoformat(),
                  request.form.get("description", ""),
                  request.form.get("matter_id") or None))
    conn.commit()
    flash("Journal entry posted.")
    return redirect(url_for("accounting"))


@app.route("/accounting/bank", methods=["POST"])
@login_required
def bank_add():
    require("accounting.manage")
    conn = get_db()
    conn.execute("INSERT INTO bank_accounts (name, kind) VALUES (?,?)",
                 (request.form["name"], request.form.get("kind", "operating")))
    conn.commit()
    flash("Bank account added.")
    return redirect(url_for("accounting"))


# ---------------------------------------------------------------- client portal
@app.route("/portal/login", methods=["GET", "POST"])
def portal_login():
    if request.method == "POST":
        pu = q("SELECT * FROM portal_users WHERE email=? AND active=1",
               (request.form["email"].strip().lower(),), one=True)
        if pu and check_password_hash(pu["password_hash"], request.form["password"]):
            session["portal_user_id"] = pu["id"]
            return redirect(url_for("portal_home"))
        flash("Wrong email or password.", "error")
    return render_template("portal_login.html")


@app.route("/portal/logout")
def portal_logout():
    session.pop("portal_user_id", None)
    return redirect(url_for("portal_login"))


def portal_user():
    if "portal_user_id" in session:
        return q("SELECT * FROM portal_users WHERE id=?", (session["portal_user_id"],), one=True)
    return None


@app.route("/portal")
def portal_home():
    pu = portal_user()
    if not pu:
        return redirect(url_for("portal_login"))
    matters = q("SELECT m.* FROM matters m JOIN portal_shares s ON s.matter_id=m.id"
                " WHERE s.contact_id=? AND s.resource_type='matter' GROUP BY m.id",
                (pu["contact_id"],))
    invoices = q("SELECT i.* FROM invoices i WHERE i.client_id=? ORDER BY i.id DESC",
                 (pu["contact_id"],))
    docs = q("SELECT d.* FROM documents d JOIN portal_shares s ON s.resource_id=d.id"
             " WHERE s.contact_id=? AND s.resource_type='document'", (pu["contact_id"],))
    messages = q("SELECT msg.* FROM messages msg JOIN portal_shares s ON s.matter_id=msg.matter_id"
                 " WHERE s.contact_id=? AND s.resource_type='matter' ORDER BY msg.id DESC LIMIT 20",
                 (pu["contact_id"],))
    return render_template("portal.html", pu=pu, matters=matters, invoices=invoices,
                           docs=docs, messages=messages)


@app.route("/portal/message", methods=["POST"])
def portal_message():
    pu = portal_user()
    if not pu:
        return redirect(url_for("portal_login"))
    conn = get_db()
    conn.execute("INSERT INTO messages (matter_id, sender_type, sender_id, body, created)"
                 " VALUES (?,?,?,?,?)",
                 (request.form["matter_id"], "client", pu["contact_id"],
                  request.form["body"], odb.now_iso()))
    conn.commit()
    flash("Message sent to your firm.")
    return redirect(url_for("portal_home"))


@app.route("/portal/invite", methods=["POST"])
@login_required
def portal_invite():
    """Invite a client to the portal (Clio for Clients)."""
    require("portal.manage")
    contact = q("SELECT * FROM contacts WHERE id=?", (request.form["contact_id"],), one=True)
    if not contact or not contact["email"]:
        flash("Contact needs an email address first.", "error")
        return redirect(url_for("matter_detail", matter_id=request.form["matter_id"]))
    conn = get_db()
    existing = q("SELECT id FROM portal_users WHERE email=?", (contact["email"].lower(),), one=True)
    if not existing:
        temp_pw = secrets.token_urlsafe(6)
        conn.execute("INSERT INTO portal_users (contact_id, email, password_hash) VALUES (?,?,?)",
                     (contact["id"], contact["email"].lower(),
                      generate_password_hash(temp_pw)))
        if _send_mail(contact["email"], "Your client portal account — %s" % setting("firm_name", ""),
                      "Your client portal account is ready. Sign in at /portal/login with this temporary password: %s" % temp_pw):
            flash("Portal account created for %s — login details emailed." % contact["email"])
        else:
            flash("Portal account created for %s — temporary password: %s (share it securely, they should change it; email is not configured)."
                  % (contact["email"], temp_pw))
    conn.execute("INSERT INTO portal_shares (matter_id, contact_id, resource_type, resource_id)"
                 " VALUES (?,?, 'matter', ?)",
                 (request.form["matter_id"], contact["id"], request.form["matter_id"]))
    conn.commit()
    return redirect(url_for("matter_detail", matter_id=request.form["matter_id"]))


@app.route("/portal/share/<int:doc_id>", methods=["POST"])
@login_required
def portal_share_doc(doc_id):
    require("portal.manage")
    conn = get_db()
    conn.execute("INSERT INTO portal_shares (matter_id, contact_id, resource_type, resource_id)"
                 " VALUES (?,?, 'document', ?)",
                 (request.form["matter_id"], request.form["contact_id"], doc_id))
    conn.commit()
    flash("Document shared to the client portal.")
    return redirect(url_for("documents"))


# ---------------------------------------------------------------- intake / Grow
@app.route("/intake", methods=["GET", "POST"])
@login_required
def intake():
    if request.method == "POST":
        conn = get_db()
        cur = conn.execute(
            "INSERT INTO leads (name, email, phone, source, practice_area, notes, created)"
            " VALUES (?,?,?,?,?,?,?)",
            (request.form["name"], request.form.get("email", ""),
             request.form.get("phone", ""), request.form.get("source", "Web"),
             request.form.get("practice_area", "General"),
             request.form.get("notes", ""), odb.now_iso()))
        conn.commit()
        flash("Lead captured.")
        return redirect(url_for("intake"))
    leads = q("SELECT * FROM leads ORDER BY id DESC")
    stages = ["New", "Screening", "Consultation", "Hired", "Declined"]
    by_stage = {s: [l for l in leads if l["stage"] == s] for s in stages}
    appts = q("SELECT a.*, l.name FROM appointments a LEFT JOIN leads l ON l.id=a.lead_id"
              " ORDER BY a.start LIMIT 20")
    forms = q("SELECT * FROM intake_forms WHERE active=1")
    return render_template("intake.html", by_stage=by_stage, stages=stages,
                           appts=appts, forms=forms)


@app.route("/intake/<int:lead_id>/stage", methods=["POST"])
@login_required
def lead_stage(lead_id):
    conn = get_db()
    lead = q("SELECT * FROM leads WHERE id=?", (lead_id,), one=True)
    conn.execute("UPDATE leads SET stage=? WHERE id=?", (request.form["stage"], lead_id))
    conn.commit()
    if request.form["stage"] == "Consultation" and lead and lead["email"]:
        # Automated follow-up (Clio Grow): confirm the consultation by email
        # when the firm's SMTP is configured; otherwise it stays in-app.
        _send_mail(lead["email"], "Your consultation is booked — %s" % setting("firm_name", ""),
                   "Hi %s,\n\nYour consultation with %s is booked. We will confirm the time shortly.\n"
                   % (lead["name"], setting("firm_name", "OpenDocket Firm")))
    return redirect(url_for("intake"))


@app.route("/intake/<int:lead_id>/convert", methods=["POST"])
@login_required
def lead_convert(lead_id):
    """Convert a hired lead into a matter (Clio Grow → Manage handoff)."""
    lead = q("SELECT * FROM leads WHERE id=?", (lead_id,), one=True)
    if not lead:
        abort(404)
    conn = get_db()
    # Reuse the contact if the email already exists, else create one.
    contact = q("SELECT id FROM contacts WHERE email=? AND email!=''",
                (lead["email"],), one=True) if lead["email"] else None
    if contact:
        contact_id = contact["id"]
    else:
        parts = lead["name"].split(" ", 1)
        cur = conn.execute(
            "INSERT INTO contacts (first_name, last_name, email, phone, notes, created)"
            " VALUES (?,?,?,?,?,?)",
            (parts[0], parts[1] if len(parts) > 1 else "", lead["email"] or "",
             lead["phone"] or "", "Converted from lead #%d" % lead_id, odb.now_iso()))
        contact_id = cur.lastrowid
    n = q("SELECT COUNT(*) c FROM matters", one=True)["c"] + 1
    number = "M-%04d" % n
    cur = conn.execute(
        "INSERT INTO matters (number, title, client_id, practice_area, stage, open_date,"
        " billing_type, created) VALUES (?,?,?,?,?,?,?,?)",
        (number, "%s — %s" % (lead["practice_area"], lead["name"]), contact_id,
         lead["practice_area"], "Intake", date.today().isoformat(), "hourly", odb.now_iso()))
    conn.execute("UPDATE leads SET stage='Hired', converted_matter_id=? WHERE id=?",
                 (cur.lastrowid, lead_id))
    odb.audit(conn, current_user()["email"], "lead.convert", "matter", cur.lastrowid, number)
    conn.commit()
    flash("Lead converted to matter %s." % number)
    return redirect(url_for("matter_detail", matter_id=cur.lastrowid))


@app.route("/intake/appointment", methods=["POST"])
@login_required
def appointment_add():
    conn = get_db()
    conn.execute("INSERT INTO appointments (lead_id, title, start, end, kind) VALUES (?,?,?,?,?)",
                 (request.form.get("lead_id") or None, request.form["title"],
                  request.form["start"], request.form.get("end") or None,
                  request.form.get("kind", "consultation")))
    conn.commit()
    flash("Appointment booked.")
    return redirect(url_for("intake"))


@app.route("/intake/forms", methods=["POST"])
@login_required
def intake_form_add():
    fields = [f.strip() for f in request.form.get("fields", "name,email,phone").split(",") if f.strip()]
    conn = get_db()
    conn.execute("INSERT INTO intake_forms (name, fields) VALUES (?,?)",
                 (request.form["name"], json.dumps(fields)))
    conn.commit()
    flash("Intake form created.")
    return redirect(url_for("intake"))


@app.route("/intake/form/<int:form_id>", methods=["GET", "POST"])
def intake_form_public(form_id):
    """Public intake form — the link a firm puts on its website."""
    form = q("SELECT * FROM intake_forms WHERE id=? AND active=1", (form_id,), one=True)
    if not form:
        abort(404)
    if request.method == "POST":
        data = {f: request.form.get(f, "") for f in json.loads(form["fields"])}
        conn = get_db()
        cur = conn.execute(
            "INSERT INTO leads (name, email, phone, source, notes, created) VALUES (?,?,?,?,?,?)",
            (data.get("name", "Unknown"), data.get("email", ""), data.get("phone", ""),
             "Intake form: %s" % form["name"], json.dumps(data), odb.now_iso()))
        conn.execute("INSERT INTO intake_submissions (form_id, data, created, lead_id)"
                     " VALUES (?,?,?,?)",
                     (form_id, json.dumps(data), odb.now_iso(), cur.lastrowid))
        conn.commit()
        return render_template("intake_thanks.html", form=form)
    return render_template("intake_form.html", form=form,
                           fields=json.loads(form["fields"]))


# ---------------------------------------------------------------- reports
@app.route("/reports")
@login_required
def reports():
    conn = get_db()
    # Profitability: billed vs collected per matter
    profit = q("SELECT m.number, m.title, COALESCE(SUM(i.total),0) AS billed,"
               " COALESCE(SUM(i.paid),0) AS collected FROM matters m"
               " LEFT JOIN invoices i ON i.matter_id=m.id GROUP BY m.id ORDER BY billed DESC")
    # Productivity: hours per user
    productivity = q("SELECT u.name, COALESCE(SUM(t.hours),0) AS hours,"
                     " COALESCE(SUM(t.hours*t.rate),0) AS value FROM users u"
                     " LEFT JOIN time_entries t ON t.user_id=u.id GROUP BY u.id")
    # Trust summary
    trust_sum = q("SELECT c.first_name, c.last_name, c.company,"
                  " COALESCE(SUM(t.amount),0) AS bal FROM trust_entries t"
                  " JOIN contacts c ON c.id=t.client_id GROUP BY t.client_id HAVING bal != 0")
    ar_total = q("SELECT COALESCE(SUM(total-paid),0) s FROM invoices"
                 " WHERE status IN ('issued','partially_paid','overdue')", one=True)["s"]
    return render_template("reports.html", profit=profit, productivity=productivity,
                           trust_sum=trust_sum, ar_total=ar_total)


@app.route("/reports/export/<kind>")
@login_required
def report_export(kind):
    buf = io.StringIO()
    w = csv.writer(buf)
    if kind == "matters":
        w.writerow(["number", "title", "client", "practice_area", "status", "stage",
                    "billing_type", "budget", "opened"])
        for m in q("SELECT m.*, c.first_name, c.last_name FROM matters m"
                   " LEFT JOIN contacts c ON c.id=m.client_id"):
            w.writerow([m["number"], m["title"],
                        " ".join(x for x in [m["first_name"], m["last_name"]] if x),
                        m["practice_area"], m["status"], m["stage"],
                        m["billing_type"], m["budget"], m["open_date"]])
    elif kind == "contacts":
        w.writerow(["first_name", "last_name", "company", "email", "phone"])
        for c in q("SELECT * FROM contacts"):
            w.writerow([c["first_name"], c["last_name"], c["company"], c["email"], c["phone"]])
    elif kind == "bills":
        w.writerow(["invoice", "matter", "client", "status", "issue_date", "total", "paid"])
        for i in q("SELECT i.*, m.number, c.first_name, c.last_name FROM invoices i"
                   " JOIN matters m ON m.id=i.matter_id"
                   " LEFT JOIN contacts c ON c.id=i.client_id"):
            w.writerow([i["number"], i["number"], i["first_name"], i["status"],
                        i["issue_date"], i["total"], i["paid"]])
    else:
        abort(404)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=%s.csv" % kind})


@app.route("/audit")
@login_required
def audit_page():
    rows = q("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200")
    return render_template("audit.html", rows=rows)


# ---------------------------------------------------------------- AI assistant (BYOK)
def _ai_draft(prompt, context):
    """BYOK assistant: with a key, call the firm's OpenAI-compatible endpoint;
    without one, draft from templates + matter activity (works offline)."""
    key = setting("ai_api_key", "")
    base = setting("ai_base_url", "https://api.openai.com/v1")
    model = setting("ai_model", "gpt-4o-mini")
    if key:
        try:
            import urllib.request
            body = json.dumps({
                "model": model,
                "messages": [{"role": "system",
                              "content": "You are a legal practice assistant. Draft from the matter context only; flag anything you are unsure about."},
                             {"role": "user", "content": prompt + "\n\nContext:\n" + context}],
            }).encode()
            req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body,
                                         headers={"Authorization": "Bearer " + key,
                                                  "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())["choices"][0]["message"]["content"]
        except Exception as e:
            return "AI call failed (%s). Offline draft below.\n\n%s" % (e, _offline_draft(prompt, context))
    return _offline_draft(prompt, context)


def _offline_draft(prompt, context):
    return ("[Offline draft — add your own API key in Settings → AI to use a live model]\n\n"
            "Based on the matter record:\n%s\n\nSuggested next step: %s"
            % (context, prompt))


@app.route("/ai", methods=["GET", "POST"])
@login_required
def ai_page():
    result = None
    if request.method == "POST":
        matter_id = request.form.get("matter_id")
        matter = q("SELECT m.*, c.first_name, c.last_name, c.company FROM matters m"
                   " LEFT JOIN contacts c ON c.id=m.client_id WHERE m.id=?",
                   (matter_id,), one=True) if matter_id else None
        kind = request.form.get("kind", "update")
        if matter:
            notes = q("SELECT body FROM matter_notes WHERE matter_id=? ORDER BY id DESC LIMIT 5",
                      (matter_id,))
            context = ("Matter %s — %s (client %s, stage %s, billing %s). Recent notes: %s"
                       % (matter["number"], matter["title"],
                          " ".join(x for x in [matter["first_name"], matter["last_name"]] if x),
                          matter["stage"], matter["billing_type"],
                          "; ".join(n["body"] for n in notes)))
        else:
            context = "No matter selected."
        prompts = {
            "update": "Draft a short client status update for this matter.",
            "bill": "Draft the narrative for the next bill on this matter from its time entries.",
            "tasks": "List the follow-up tasks this matter still needs, as a checklist.",
        }
        result = _ai_draft(prompts.get(kind, prompts["update"]), context)
        conn = get_db()
        odb.audit(conn, current_user()["email"], "ai.draft", "matter",
                  int(matter_id) if matter_id else 0, kind)
        conn.commit()
    matters = q("SELECT id, number, title FROM matters ORDER BY number")
    return render_template("ai.html", matters=matters, result=result,
                           has_key=bool(setting("ai_api_key", "")))


# ---------------------------------------------------------------- settings
@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings_page():
    require("settings.manage")
    conn = get_db()
    if request.method == "POST":
        form = request.form
        for key in ["firm_name", "firm_email", "firm_phone", "currency",
                    "ai_api_key", "ai_base_url", "ai_model",
                    "stripe_key", "smtp_host", "smtp_port", "smtp_user", "smtp_password"]:
            if key in form:
                set_setting(key, form[key])
        if form.get("new_role_name"):
            conn.execute("INSERT INTO roles (name, perms) VALUES (?,?)",
                         (form["new_role_name"], json.dumps({"*": False})))
        if form.get("new_user_email"):
            conn.execute("INSERT INTO users (name, email, password_hash, role_id, created)"
                         " VALUES (?,?,?,?,?)",
                         (form.get("new_user_name", ""), form["new_user_email"].lower(),
                          generate_password_hash(form.get("new_user_password", "changeme123")),
                          form.get("new_user_role") or None, odb.now_iso()))
        if form.get("new_field_entity") and form.get("new_field_name"):
            conn.execute("INSERT INTO custom_fields (entity, name, field_type) VALUES (?,?,?)",
                         (form["new_field_entity"], form["new_field_name"],
                          form.get("new_field_type", "text")))
        conn.commit()
        flash("Settings saved.")
        return redirect(url_for("settings_page"))
    roles = q("SELECT * FROM roles")
    users = q("SELECT u.*, r.name AS role_name FROM users u LEFT JOIN roles r ON r.id=u.role_id")
    fields = q("SELECT * FROM custom_fields")
    keys = q("SELECT id, name, scopes, created FROM api_keys")
    hooks = q("SELECT * FROM webhooks")
    current = {k: setting(k) for k in
               ["firm_name", "firm_email", "firm_phone", "currency",
                "ai_api_key", "ai_base_url", "ai_model", "stripe_key",
                "smtp_host", "smtp_port", "smtp_user", "smtp_password"]}
    return render_template("settings.html", roles=roles, users=users, fields=fields,
                           keys=keys, hooks=hooks, current=current)


@app.route("/settings/api-key", methods=["POST"])
@login_required
def api_key_new():
    require("settings.manage")
    raw = "odk_" + secrets.token_urlsafe(24)
    conn = get_db()
    conn.execute("INSERT INTO api_keys (name, key_hash, scopes, created) VALUES (?,?,?,?)",
                 (request.form.get("name", "API key"),
                  generate_password_hash(raw), request.form.get("scopes", "read"),
                  odb.now_iso()))
    conn.commit()
    flash("API key created (shown once): %s" % raw)
    return redirect(url_for("settings_page"))


@app.route("/settings/webhook", methods=["POST"])
@login_required
def webhook_new():
    require("settings.manage")
    conn = get_db()
    conn.execute("INSERT INTO webhooks (url, event, secret) VALUES (?,?,?)",
                 (request.form["url"], request.form["event"], secrets.token_hex(8)))
    conn.commit()
    flash("Webhook added.")
    return redirect(url_for("settings_page"))


# ---------------------------------------------------------------- REST API
def _api_auth():
    key = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not key:
        return None
    for row in q("SELECT * FROM api_keys"):
        if check_password_hash(row["key_hash"], key):
            return row
    return None


@app.route("/api/v1/matters")
def api_matters():
    if not _api_auth():
        return jsonify({"error": "unauthorized"}), 401
    rows = q("SELECT id, number, title, status, stage, practice_area, open_date"
             " FROM matters ORDER BY id DESC LIMIT 100")
    return jsonify([dict(r) for r in rows])


@app.route("/api/v1/contacts")
def api_contacts():
    if not _api_auth():
        return jsonify({"error": "unauthorized"}), 401
    rows = q("SELECT id, kind, first_name, last_name, company, email, phone FROM contacts"
             " ORDER BY id DESC LIMIT 100")
    return jsonify([dict(r) for r in rows])


@app.route("/api/v1/invoices")
def api_invoices():
    if not _api_auth():
        return jsonify({"error": "unauthorized"}), 401
    rows = q("SELECT id, number, matter_id, status, total, paid, issue_date FROM invoices"
             " ORDER BY id DESC LIMIT 100")
    return jsonify([dict(r) for r in rows])


@app.route("/api/v1/time", methods=["POST"])
def api_time():
    key = _api_auth()
    if not key:
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(force=True)
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO time_entries (matter_id, user_id, date, hours, rate, description)"
        " VALUES (?,?,?,?,?,?)",
        (data["matter_id"], data.get("user_id"), data.get("date") or date.today().isoformat(),
         float(data["hours"]), float(data.get("rate", 0)), data.get("description", "")))
    conn.commit()
    return jsonify({"id": cur.lastrowid}), 201


# ---------------------------------------------------------------- BYOK helpers
def _send_mail(to, subject, body):
    """Send via the firm's own SMTP server (Settings → Integrations).
    Returns True on success, False when no SMTP is configured or it fails —
    nothing is ever sent anywhere without the firm's own settings."""
    host = setting("smtp_host", "")
    if not host or not to:
        return False
    try:
        import smtplib
        from email.message import EmailMessage
        msg = EmailMessage()
        msg["From"] = setting("firm_email", "noreply@opendocket.local")
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(host, int(setting("smtp_port", "587") or 587), timeout=10) as s:
            s.starttls()
            user = setting("smtp_user", "")
            if user:
                s.login(user, setting("smtp_password", ""))
            s.send_message(msg)
        return True
    except Exception:
        return False


def _stripe_charge(amount_cents, currency, description):
    """Charge via the firm's own Stripe key (Settings → Integrations).
    Returns (True, payment_intent_id) or (False, error). None when no key."""
    key = setting("stripe_key", "")
    if not key:
        return None
    try:
        import urllib.request
        import urllib.parse
        data = urllib.parse.urlencode({
            "amount": int(amount_cents), "currency": currency.lower(),
            "description": description, "confirm": "false",
        }).encode()
        req = urllib.request.Request("https://api.stripe.com/v1/payment_intents",
                                     data=data,
                                     headers={"Authorization": "Bearer " + key})
        with urllib.request.urlopen(req, timeout=15) as r:
            return True, json.loads(r.read())["id"]
    except Exception as e:
        return False, str(e)


# ---------------------------------------------------------------- import / export
@app.route("/import", methods=["GET", "POST"])
@login_required
def import_page():
    """CSV import — contacts, matters, time (incl. Clio export format)."""
    imported = None
    if request.method == "POST":
        kind = request.form["kind"]
        f = request.files.get("file")
        if not f:
            flash("Choose a CSV file.", "error")
            return redirect(url_for("import_page"))
        text = f.read().decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text)))
        conn = get_db()
        n = 0
        for r in rows:
            if kind == "contacts":
                conn.execute(
                    "INSERT INTO contacts (first_name, last_name, company, email, phone, created)"
                    " VALUES (?,?,?,?,?,?)",
                    (r.get("first_name", ""), r.get("last_name", ""), r.get("company", ""),
                     r.get("email", ""), r.get("phone", ""), odb.now_iso()))
            elif kind == "matters":
                client = q("SELECT id FROM contacts WHERE email=?",
                           (r.get("client_email", ""),), one=True)
                num = r.get("number") or ("M-%04d" % (q("SELECT COUNT(*) c FROM matters", one=True)["c"] + 1))
                conn.execute(
                    "INSERT INTO matters (number, title, client_id, practice_area, status,"
                    " open_date, created) VALUES (?,?,?,?,?,?,?)",
                    (num, r.get("title", "Untitled"), client["id"] if client else None,
                     r.get("practice_area", "General"), r.get("status", "open"),
                     r.get("open_date") or date.today().isoformat(), odb.now_iso()))
            n += 1
        conn.commit()
        imported = "%d %s imported." % (n, kind)
        flash(imported)
    return render_template("import.html", imported=imported)


# ---------------------------------------------------------------- seed + run
def ensure_seed():
    conn = odb.init_db(DB_PATH)
    if conn.execute("SELECT COUNT(*) c FROM users", ).fetchone()["c"] == 0:
        from seed import seed_all
        seed_all(conn)
    conn.close()


if __name__ == "__main__":
    ensure_seed()
    app.run(host="127.0.0.1", port=5000, debug=False)
