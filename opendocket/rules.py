"""OpenDocket — court-rules deadline engine + LEDES 1998B e-billing.

The court-rules engine is Clio's CalendarRules-style feature: a trigger
event plus a published rule gives a due date, skipping weekends and
federal holidays, and extending to the next business day when the last
day falls on a weekend/holiday (FRCP 6(a)(1)(C)).
"""
from datetime import date, timedelta

# US federal holidays, 2026-2027 (observed dates).
FEDERAL_HOLIDAYS = {
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 5, 25),
    date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 10, 12),
    date(2026, 11, 11), date(2026, 11, 26), date(2026, 12, 25),
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 5, 31),
    date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6), date(2027, 10, 11),
    date(2027, 11, 11), date(2027, 11, 25), date(2027, 12, 24),
}

# Rule packs. counting: "calendar" = calendar days, "court" = court/business days.
# extend: last day rolls forward to the next business day (FRCP 6(a)(1)(C)).
RULES = {
    "FRCP-12a1": {"name": "Answer a complaint (FRCP 12(a)(1))", "days": 21,
                  "counting": "calendar", "jurisdiction": "US Federal",
                  "trigger": "Service of summons and complaint"},
    "FRCP-6a": {"name": "Respond to a motion (FRCP 6(a))", "days": 14,
                "counting": "calendar", "jurisdiction": "US Federal",
                "trigger": "Service of the motion"},
    "FRCP-26a1": {"name": "Initial disclosures (FRCP 26(a)(1))", "days": 14,
                  "counting": "calendar", "jurisdiction": "US Federal",
                  "trigger": "Rule 26(f) conference"},
    "FRCP-33b2": {"name": "Answer interrogatories (FRCP 33(b)(2))", "days": 30,
                  "counting": "calendar", "jurisdiction": "US Federal",
                  "trigger": "Service of interrogatories"},
    "FRCP-34b2": {"name": "Respond to document requests (FRCP 34(b)(2))", "days": 30,
                  "counting": "calendar", "jurisdiction": "US Federal",
                  "trigger": "Service of requests for production"},
    "FRCP-56b": {"name": "Respond to summary judgment (FRCP 56(b))", "days": 21,
                 "counting": "calendar", "jurisdiction": "US Federal",
                 "trigger": "Service of the motion"},
    "FRCP-59b": {"name": "Motion for new trial (FRCP 59(b))", "days": 28,
                 "counting": "calendar", "jurisdiction": "US Federal",
                 "trigger": "Entry of judgment"},
    "FRAP-4a1": {"name": "Notice of appeal, civil (FRAP 4(a)(1))", "days": 30,
                 "counting": "calendar", "jurisdiction": "US Federal",
                 "trigger": "Entry of judgment or order"},
    "CA-CCP-2030": {"name": "Respond to interrogatories (CA CCP 2030.260)", "days": 30,
                    "counting": "calendar", "jurisdiction": "California",
                    "trigger": "Service of interrogatories"},
    "CA-CCP-2031": {"name": "Respond to inspection demands (CA CCP 2031.260)", "days": 30,
                    "counting": "calendar", "jurisdiction": "California",
                    "trigger": "Service of inspection demand"},
    "CA-CCP-430": {"name": "Answer / demurrer (CA CCP 430.40)", "days": 30,
                   "counting": "calendar", "jurisdiction": "California",
                   "trigger": "Service of summons and complaint"},
    "NY-CPLR-3012": {"name": "Answer (NY CPLR 3012(a))", "days": 20,
                     "counting": "calendar", "jurisdiction": "New York",
                     "trigger": "Service of summons and complaint"},
    "NY-CPLR-3120": {"name": "Respond to discovery demands (NY CPLR 3120)", "days": 20,
                     "counting": "calendar", "jurisdiction": "New York",
                     "trigger": "Service of discovery demand"},
    "TX-TRCP-99": {"name": "Answer (TX TRCP 99) — Monday after 20 days", "days": 20,
                   "counting": "calendar", "jurisdiction": "Texas",
                   "trigger": "Service of citation and petition", "monday_rule": True},
    "TX-TRCP-194": {"name": "Respond to discovery (TX TRCP 194)", "days": 30,
                    "counting": "calendar", "jurisdiction": "Texas",
                    "trigger": "Service of discovery requests"},
    "UK-CPR-15": {"name": "File a defence (UK CPR 15.4)", "days": 14,
                  "counting": "calendar", "jurisdiction": "England & Wales",
                  "trigger": "Service of particulars of claim"},
    "UK-CPR-31": {"name": "Disclosure (UK CPR 31)", "days": 28,
                  "counting": "calendar", "jurisdiction": "England & Wales",
                  "trigger": "Order for standard disclosure"},
}


def is_business_day(d):
    return d.weekday() < 5 and d not in FEDERAL_HOLIDAYS


def next_business_day(d):
    d = d + timedelta(days=1)
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


def add_business_days(start, n):
    d = start
    added = 0
    while added < n:
        d += timedelta(days=1)
        if is_business_day(d):
            added += 1
    return d


def compute_deadline(trigger, rule_id):
    """Return (due_date, explanation) for a trigger date and rule id."""
    rule = RULES[rule_id]
    if rule["counting"] == "court":
        due = add_business_days(trigger, rule["days"])
    else:
        due = trigger + timedelta(days=rule["days"])
    if rule.get("monday_rule"):
        # Texas: answer due the Monday next following 20 days after service.
        while due.weekday() != 0:
            due += timedelta(days=1)
    elif not is_business_day(due):
        due = next_business_day(due)
    expl = ("%s: %d %s days from %s; last day %s, extended to next business day"
            % (rule["name"], rule["days"], rule["counting"],
               trigger.isoformat(), due.isoformat()))
    return due, expl


# --- UTBMS codes (LEDES task / activity / expense) -------------------------
UTBMS_TASKS = {
    "L110": "Fact investigation / development",
    "L120": "Analysis / strategy",
    "L130": "Experts / consultants",
    "L140": "Document / file management",
    "L150": "Budgeting",
    "L160": "Settlement / non-binding ADR",
    "L190": "Other case assessment, development and administration",
    "L210": "Pleadings",
    "L220": "Preliminary injunctions / provisional remedies",
    "L230": "Court-mandated conferences",
    "L240": "Dispositive motions",
    "L250": "Other written motions and submissions",
    "L260": "Class action certification and notice",
    "L310": "Written discovery",
    "L320": "Document production",
    "L330": "Depositions",
    "L340": "Expert discovery",
    "L350": "Discovery motions",
    "L390": "Other discovery",
    "L410": "Fact witnesses",
    "L420": "Expert witnesses",
    "L430": "Written motions and submissions",
    "L440": "Other trial preparation and support",
    "L450": "Trial and hearing attendance",
    "L460": "Post-trial motions and submissions",
    "L470": "Enforcement",
    "L510": "Appellate motions and submissions",
    "L520": "Appellate briefs",
    "L530": "Oral argument",
}
UTBMS_ACTIVITIES = {
    "A101": "Plan and prepare for",
    "A102": "Research",
    "A103": "Draft / revise",
    "A104": "Review / analyze",
    "A105": "Communicate (in firm)",
    "A106": "Communicate (with client)",
    "A107": "Communicate (other outside counsel)",
    "A108": "Communicate (other external)",
    "A109": "Appear for / attend",
    "A110": "Manage data / files",
    "A111": "Other",
}
UTBMS_EXPENSES = {
    "E101": "Copying", "E102": "Outside printing", "E103": "Word processing",
    "E104": "Facsimile", "E105": "Telephone", "E106": "Online research",
    "E107": "Delivery services / messengers", "E108": "Postage",
    "E109": "Local travel", "E110": "Out-of-town travel", "E111": "Meals",
    "E112": "Court fees", "E113": "Subpoena fees", "E114": "Witness fees",
    "E115": "Deposition transcripts", "E116": "Trial transcripts",
    "E117": "Trial exhibits", "E118": "Litigation support vendors",
    "E119": "Experts", "E120": "Private investigators", "E121": "Arbitrators / mediators",
    "E122": "Local counsel", "E123": "Other professionals", "E124": "Other",
}


def ledes_1998b(invoice, lines, firm_id="OPENFIRM"):
    """Build a LEDES 1998B file (pipe-delimited) for an invoice dict + lines.

    Each line: dict with date, description, qty, rate, amount, utbms_task,
    utbms_activity, utbms_expense, kind ('time'|'expense'), timekeeper.
    """
    out = ["LEDES1998B[]"]
    inv_date = invoice.get("issue_date", "")
    start = invoice.get("billing_start", inv_date)
    end = invoice.get("billing_end", inv_date)
    for i, ln in enumerate(lines, 1):
        kind = ln.get("kind", "time")
        if kind == "expense":
            fee_exp = "E"
            task, activity, expense = "", "", ln.get("utbms_expense", "E124")
        else:
            fee_exp = "F"
            task = ln.get("utbms_task", "L190")
            activity = ln.get("utbms_activity", "A103")
            expense = ""
        row = [
            inv_date, invoice["number"], str(invoice.get("client_id", "")),
            str(invoice.get("matter_id", "")), "%.2f" % invoice["total"],
            start, end, invoice.get("notes", "") or "",
            str(i), fee_exp, "%.2f" % ln.get("qty", 1),
            "0.00", "%.2f" % ln["amount"], ln.get("date", inv_date),
            task, expense, activity,
            ln.get("timekeeper", "TK1"), ln.get("description", ""),
            firm_id, "%.2f" % ln.get("rate", 0),
            ln.get("timekeeper_name", "Staff Attorney"), "Attorney",
            str(invoice.get("client_id", "")),
        ]
        out.append("|".join(row))
    return "\n".join(out) + "\n"
