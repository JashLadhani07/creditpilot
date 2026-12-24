"""Turns engine results into user-facing labels and Markdown. No internal field names leave here."""
import domain, payment, planner

def inr(v):
    if v is None:
        return "Not available"
    s = str(abs(int(v)))
    head, tail = s[:-3], s[-3:]
    while head:
        head, tail = head[:-2], head[-2:] + "," + tail
    return "₹" + tail

def pct(v):
    return "Not available" if v is None else f"{v}%"

def _issues(d):
    return [{"Priority": i["priority"], "Issue": i["title"], "Why": i["why"]} for i in domain.issues(d)]

def disputes(rows):
    return {"Disputes": [{"Account": r["account"], "Status": r["status"].title(), "Filed on": r.get("filed_on") or "Not filed"}
                         for r in rows] or "No disputes saved."}

def build(name, args, reports):
    d = reports[-1]
    u = domain.utilisation(d)
    if name == "get_accounts":
        return {"Accounts in latest saved report": [{"Account": a["name"], "Type": a["type"].title(), "Status": a["status"].title(),
                "Outstanding": inr(a["balance"]), "Limit": inr(a["limit"]), "Utilisation": pct(u["cards"].get(a["name"])),
                "Overdue": inr(a["overdue"])} for a in d["accounts"]],
                "Note": "This lists what was saved. If extraction missed an account, add it on the Report page."}
    if name == "get_payment_advice":
        rows = []
        for a in domain.cards(d):
            if a["min_due"] is None:
                rows.append({"Card": a["name"], "Suggested payment": "Not available", "Advice": "Add the minimum due."})
                continue
            r = payment.decide(d, a["name"], d["cash"], d["essentials"], d["buffer"], min(a["min_due"], a["balance"]), a["balance"], apr=a["apr"])
            rows.append({"Card": a["name"], "Suggested payment": inr(r["recommended"]), "Advice": r["advice"]})
        return {"Payment advice (each card on its own)": rows or "No open card with a known balance.",
                "Note": "Each row assumes only other accounts' dues are paid. Uses the saved report balance as the statement balance."}
    if name == "get_score_plan":
        items = planner.moves(d, args.get("score"))
        return {"Score moves in order": [{"Move": m["title"], "Money": inr(m["cost"]), "When": "Now" if m["when"] == "now" else "Later",
                                          "Modelled points": f"+{m['gain_low']} to +{m['gain_high']}"} for m in items] or "No payment move found.",
                "Note": "Points come from CredPilot's experimental model, not a bureau formula."}
    if name == "get_issues":
        return {"Issues to address": _issues(d) or "None found in the saved data."}
    if name == "get_roadmap":
        plan = domain.recommend(d)
        return {"Issues to address": _issues(d) or "None found in the saved data.",
                "Suggested extra payments": [{"Account": k, "Amount": inr(v)} for k, v in plan["payments"].items()] or "None with the current safe budget.",
                "Note": plan["reason"] + " Lower balances reduce utilisation; no score change can be promised."}
    if name == "compare_reports":
        if len(reports) < 2:
            return {"Unavailable": "A second report is needed for a comparison."}
        c = domain.compare(reports[0], d)
        return {"Account changes": [{"Account": x["name"], "Balance before": inr(x["balance_before"]), "Balance now": inr(x["balance_after"]),
                "Overdue now": inr(x["overdue_after"]), "Note": x["note"] or "-"} for x in c["changes"]],
                "Earlier issues": [{"Issue": x["title"], "Result": x["state"]} for x in c["checks"]] or "None."}
    if name == "simulate":
        try:
            r = domain.simulate(d, {args["account"]: int(args["amount"])})
        except (ValueError, KeyError, TypeError) as e:
            return {"Unavailable": str(e)}
        return {"Effect of this payment": [{"Card": k, "Now": pct(u["cards"][k]), "After": pct(v)} for k, v in r["utilisation"]["cards"].items()]
                + [{"Card": "Overall", "Now": pct(u["overall"]), "After": pct(r["utilisation"]["overall"])}],
                "Note": f"Safe budget left: {inr(r['remaining'])}. This is an estimate and predicts no score change."}
    return {"Overall card utilisation": pct(u["overall"]), "Total dues": inr(domain.dues(d)), "Safe extra budget": inr(domain.safe_budget(d))}

def markdown(data):
    if "results" in data:
        return "\n\n".join(f"{r['text']}\n\nSource: {r['source']} ({r['date']})" for r in data["results"])
    parts = []
    for title, value in data.items():
        if isinstance(value, list):
            cols = list(value[0])
            rows = [cols, ["---"] * len(cols)] + [[str(row[c]).replace("|", "/") for c in cols] for row in value]
            parts.append(f"### {title}\n" + "\n".join("| " + " | ".join(map(str, r)) + " |" for r in rows))
        else:
            parts.append(value if title in ("Note", "Unavailable") else f"**{title}:** {value}")
    return "\n\n".join(parts)
