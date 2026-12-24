"""Payment advice. Deterministic; reuses the dues rules of the simulator's engine."""
import domain

def decide(report, account, cash, essentials, buffer, min_due, outstanding, statement=None, apr=None, custom=None):
    others = domain.dues({"accounts": [a for a in (report or {}).get("accounts", []) if a["name"] != account]})
    available = max(0, cash - essentials - buffer - others)
    full = statement if statement is not None else outstanding
    def option(label, pay):
        left = outstanding - pay
        return {"label": label, "payment": pay, "affordable": pay <= available, "cash_after": cash - pay,
                "balance_after": left, "interest": None if apr is None else round(left * apr / 1200, 2)}
    options = [option("Minimum due", min_due), option("Full statement balance", full)]
    if min_due <= available < full:
        options.append(option("Most you can safely afford", available))
    if custom is not None:
        options.append(option("Your amount", custom))
    if available < min_due:
        advice, pay = "You cannot safely cover the minimum due. Contact your lender before the due date.", available
    elif available >= full:
        advice, pay = "Pay the full statement balance by the due date.", full
    else:
        advice, pay = "Pay more than the minimum, up to your safe amount, by the due date.", available
    return {"advice": advice, "recommended": pay, "available": available, "reserved_for_other_dues": others, "options": options,
            "notes": ["Paying at least the minimum on time generally avoids a late-payment consequence.",
                      "An unpaid balance may accrue interest.",
                      "Full payment on time generally avoids purchase interest if your card's grace-period conditions are met.",
                      "Interest is a rough one-month estimate." if apr is not None else "Interest cannot be calculated without the rate.",
                      "Terms vary by lender."]}
