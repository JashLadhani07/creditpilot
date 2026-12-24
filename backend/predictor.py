"""CredPilot score model (exp-2.0). Deterministic and explainable. NOT a bureau formula.

What is borrowed from public sources:
  Factor weights follow FICO's published breakdown (myfico.com): payment history 35%,
  amounts owed 30%, new credit 10%. Length of history (15%) and credit mix (10%) are not
  modelled because a single report snapshot cannot support them. CIBIL names similar
  factors but does not publish its weights or formula.
What is a project assumption:
  every curve, cap and the range below. Recalibrate them against real score outcomes.

The model only ever measures the CHANGE between two financial profiles and adds it to the
user's own actual score. It never invents a score from nothing.
"""
import domain

VERSION = "exp-2.0"
SPAN = 900 - 300
BUDGET = {"utilisation": round(SPAN * .25), "loans": round(SPAN * .05),     # amounts owed, 30%
          "history": round(SPAN * .35), "new_credit": round(SPAN * .10)}
# (utilisation %, how good that level is from 0 to 1); straight lines in between
CURVE = [(0, 1.0), (10, 1.0), (30, .80), (50, .55), (75, .25), (100, 0.0)]
OVERALL_WEIGHT = .70        # the rest is the average of the individual cards
RECOVERY = .40              # clearing an overdue wins back only part: the late mark stays on file
ON_TIME, ON_TIME_MAX, LATE, LATE_MAX = 3, 18, 40, 80
ENQUIRY, ENQUIRY_MAX = 8, 40
LOW_SHARE = .40             # the low end of a range assumes 40% of the modelled change
HEADROOM = 300              # gains shrink once the score is within 300 points of 900


def curve(u):
    if u is None:
        return None
    u = max(0, min(100, u))
    for (x1, y1), (x2, y2) in zip(CURVE, CURVE[1:]):
        if u <= x2:
            return y1 + (y2 - y1) * (u - x1) / (x2 - x1)


def utilisation_quality(data):
    u = domain.utilisation(data)
    if u["overall"] is None:
        return None
    each = [curve(v) for v in u["cards"].values()]
    return OVERALL_WEIGHT * curve(u["overall"]) + (1 - OVERALL_WEIGHT) * sum(each) / len(each)


def overdue_penalty(data):
    """0 with nothing overdue, up to 0.8 of the payment-history budget."""
    late = [a for a in data["accounts"] if a["overdue"] or a["status"] == "overdue"]
    if not late:
        return 0
    total = sum(a["overdue"] or 0 for a in late)
    return min(.8, .40 + .20 * min(1, total / 50000) + .10 * (len(late) - 1))


def raw_factors(before, after, events=(), score=None):
    """Unrounded (name, points, why). events: (due_date, paid_on) pairs since the anchor."""
    out = []
    names = lambda d: {a["name"] for a in d["accounts"]}
    if names(before) <= names(after):  # a vanished account is never treated as an improvement
        q1, q2 = utilisation_quality(before), utilisation_quality(after)
        if q1 is not None and q2 is not None:
            a, b = domain.utilisation(before)["overall"], domain.utilisation(after)["overall"]
            out.append(("Card utilisation", BUDGET["utilisation"] * (q2 - q1),
                        f"Overall utilisation {a}% to {b}%." if a != b else "Spread across cards changed."))
        if all(x["overdue"] is not None for x in after["accounts"]):
            change = overdue_penalty(before) - overdue_penalty(after)
            out.append(("Overdue amounts", BUDGET["history"] * change * (RECOVERY if change > 0 else 1),
                        "Overdue cleared; the past late mark still counts." if change > 0 else "Overdue increased."))
        loans = lambda d: sum(x["balance"] or 0 for x in d["accounts"] if x["type"] == "loan")
        if loans(before) and all(x["balance"] is not None for x in after["accounts"]):
            out.append(("Loan balances", BUDGET["loans"] * (loans(before) - loans(after)) / loans(before),
                        "Share of loan balance repaid."))
    extra = len(after.get("enquiries", [])) - len(before.get("enquiries", []))
    if extra > 0:
        out.append(("New enquiries", -min(ENQUIRY_MAX, extra * ENQUIRY), f"{extra} more enquiries listed."))
    late = sum(1 for due, paid in events if paid > due)
    months = {paid[:7] for due, paid in events if paid <= due}
    out.append(("On-time payments", min(ON_TIME_MAX, len(months) * ON_TIME), f"{len(months)} month(s) with an on-time payment."))
    out.append(("Late payments", -min(LATE_MAX, late * LATE), f"{late} late payment(s) recorded."))
    scale = 1 if score is None else min(1, max(0, 900 - score) / HEADROOM)
    return [(n, p * scale if p > 0 else p, w) for n, p, w in out]


def factors(before, after, events=(), score=None):
    return [{"factor": n, "points": round(p), "why": w}
            for n, p, w in raw_factors(before, after, events, score) if round(p)]


def span(items):
    """(low, high) change in points for a list of factors."""
    up = sum(i["points"] for i in items if i["points"] > 0)
    down = sum(i["points"] for i in items if i["points"] < 0)
    return round(up * LOW_SHARE + down), round(up + down * LOW_SHARE)


def clamp(v):
    return min(900, max(300, v))


def predict(score, items):
    low, high = span(items)
    return {"low": clamp(score + low), "high": clamp(score + high), "factors": items, "model_version": VERSION,
            "confidence": "Low (not yet tested against real outcomes)",
            "assumptions": "An estimate, not a bureau score. No change at all is possible, and reports update with a delay."}
