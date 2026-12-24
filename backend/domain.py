"""Pure financial logic: no database or web code, so it is easy to test."""
GUIDE = 30  # utilisation guideline (%). Our heuristic, not a CIBIL rule.

def pct(balance, limit):
    return round(balance * 100 / limit, 1) if limit and balance is not None else None

def cards(data):
    return [a for a in data["accounts"] if a["type"] == "card" and a["status"] != "closed"
            and a["limit"] and a["balance"] is not None]

def utilisation(data):
    c = cards(data)
    return {"cards": {a["name"]: pct(a["balance"], a["limit"]) for a in c},
            "overall": pct(sum(a["balance"] for a in c), sum(a["limit"] for a in c))}

def dues(data):
    return sum(max(a["min_due"] or 0, a["overdue"] or 0) for a in data["accounts"])

def missing_dues(data):
    return [a["name"] for a in data["accounts"] if a["status"] != "closed" and a["min_due"] is None]

def safe_budget(data):
    if missing_dues(data):
        return 0
    return max(0, data["cash"] - data["essentials"] - data["buffer"] - dues(data))

def issues(data):
    found, seen = [], set()
    def add(kind, name, priority, title, why):
        found.append({"key": f"{kind}:{name}", "kind": kind, "name": name,
                      "priority": priority, "title": title, "why": why})
    for a in data["accounts"]:
        n = a["name"]
        if a["overdue"] or a["status"] == "overdue":
            add("overdue", n, 1, f"Clear the overdue amount on {n}", f"₹{a['overdue']:,} is shown as overdue." if a["overdue"] else "Marked overdue; the amount is unknown.")
        if a["disputed"]:
            add("verify", n, 1, f"Gather evidence and dispute {n}", "You marked this entry as wrong.")
        if a["status"] == "closed" and a["balance"]:
            add("closed", n, 2, f"Check the closed account {n}", "It is closed but still shows a balance.")
        ident = (n.strip().lower(), a["type"])
        if ident in seen:
            add("duplicate", n, 2, f"Check whether {n} is listed twice", "Two entries share a name and type.")
        seen.add(ident)
    for name, u in utilisation(data)["cards"].items():
        if u > GUIDE:
            add("util", name, 2 if u >= 75 else 3, f"Reduce the balance on {name}", f"Utilisation is {u:g}%, above our {GUIDE}% guideline.")
    for e in data["enquiries"]:
        if not e["recognised"]:
            add("enquiry", e["lender"], 4, f"Verify the enquiry from {e['lender']}", "You do not recognise it.")
    ranked = sorted(found, key=lambda i: i["priority"])
    return [{**i, "severity": i["priority"], "priority": n} for n, i in enumerate(ranked, 1)]

def simulate(data, payments):
    """payments are extra amounts paid on top of minimum dues."""
    by_name = {a["name"]: dict(a) for a in cards(data)}
    total, budget = sum(payments.values()), safe_budget(data)
    if total > budget:
        raise ValueError(f"₹{total:,} exceeds your safe budget of ₹{budget:,}.")
    saved, unknown = 0.0, []
    for name, amount in payments.items():
        if name not in by_name:
            raise ValueError(f"{name} is not an open card with a known balance and limit.")
        if amount < 0:
            raise ValueError(f"The payment to {name} cannot be negative.")
        card = by_name[name]
        most = max(0, card["balance"] - max(card["min_due"] or 0, card["overdue"] or 0))
        if amount > most:
            raise ValueError(f"The extra payment to {name} cannot exceed ₹{most:,}: its balance less the dues.")
        a = by_name[name]
        a["balance"] -= amount
        if amount and a["apr"] is None:
            unknown.append(name)
        elif amount:
            saved += amount * a["apr"] / 1200
    return {"utilisation": utilisation({"accounts": list(by_name.values())}),
            "remaining": budget - total, "monthly_interest_saved": round(saved, 2),
            "rate_missing": unknown}

def compare(old, new):
    """Check each earlier issue against the newer snapshot."""
    spelling = {a["name"].strip().casefold(): a["name"] for a in old["accounts"]}
    new = {**new, "accounts": [{**a, "name": spelling.get(a["name"].strip().casefold(), a["name"])} for a in new["accounts"]]}
    now = {i["key"] for i in issues(new)}
    names = {a["name"] for a in new["accounts"]}
    needed = {"util": ["limit", "balance"], "overdue": ["overdue"], "closed": ["balance"]}
    def unknown(i):
        rows = [a for a in new["accounts"] if a["name"] == i["name"]]
        return any(a[f] is None for a in rows for f in needed.get(i["kind"], [])) or (
            i["kind"] == "util" and any(a["status"] == "closed" for a in rows))
    result = []
    for i in issues(old):
        if i["kind"] != "enquiry" and i["name"] not in names:
            state = "Cannot verify: account missing"
        elif i["key"] not in now and unknown(i):
            state = "Cannot verify: value missing or account closed"
        elif i["kind"] == "enquiry" or i["kind"] == "verify":
            state = "Still open" if i["key"] in now else "Check the report: flag no longer set"
        else:
            state = "Still present" if i["key"] in now else "Verified resolved"
        result.append({"title": i["title"], "state": state})
    before, after = utilisation(old), utilisation(new)
    was = {a["name"]: a for a in old["accounts"]}
    is_now = {a["name"]: a for a in new["accounts"]}
    changes = []
    for n in {**was, **is_now}:
        a, b = was.get(n), is_now.get(n)
        changes.append({"name": n, "note": "New account" if not a else "Not in latest report (not assumed closed)" if not b else "",
            **{f"{k}_{w}": (r or {}).get(k) for k in ("balance", "overdue", "status") for w, r in (("before", a), ("after", b))},
            "use_before": before["cards"].get(n), "use_after": after["cards"].get(n)})
    same = old.get("report_date") is not None and old.get("report_date") == new.get("report_date")
    return {"before": before, "after": after, "checks": result, "changes": changes, "same_date": same}

def recommend(data):
    """Dues first. Then: costliest card if all rates are known, else bring cards down to the guideline."""
    left, plan, c = safe_budget(data), {}, cards(data)
    due = lambda a: max(a["min_due"] or 0, a["overdue"] or 0)
    by_rate = all(a["apr"] is not None for a in c)
    order = sorted(c, key=lambda a: a["apr"] if by_rate else a["balance"] / a["limit"], reverse=True)
    for floor in ([0] if by_rate else [GUIDE, 0]):
        for a in order:
            room = a["balance"] - due(a) - a["limit"] * floor // 100 - plan.get(a["name"], 0)
            pay = max(0, min(left, room))
            if pay:
                plan[a["name"]] = plan.get(a["name"], 0) + pay
                left -= pay
    return {"dues_first": {a["name"]: due(a) for a in data["accounts"] if due(a)}, "payments": plan,
            "reason": "Pay dues first. Then highest interest rate." if by_rate else
            "Pay dues first. Then bring the most utilised cards toward 30%, as some interest rates are unknown."}
