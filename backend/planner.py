"""Turns a financial profile into ranked score moves and a payoff forecast. Pure functions."""
import copy, math
import domain, predictor

LEVELS = (75, 50, 30, 10)


def pay(data, account, amount):
    """Apply one payment to a profile in place (also used for recorded payments)."""
    for a in data["accounts"]:
        if a["name"] == account:
            for f in ("overdue", "min_due", "balance"):
                a[f] = None if a[f] is None else max(0, a[f] - amount)
            if a["status"] == "overdue" and a["overdue"] == 0:
                a["status"] = "active"
    data["cash"] = max(0, data["cash"] - amount)


def _total(start, now, score):
    return sum(p for _, p, _ in predictor.raw_factors(start, now, score=score))


class _Route:
    """Builds moves one after another, so each gain is measured on top of the earlier ones."""
    def __init__(self, data, score):
        self.start, self.now, self.score = data, copy.deepcopy(data), score
        self.moves, self.points = [], 0.0

    def add(self, kind, account, title, why, amount, when):
        before = self.points
        if amount:
            pay(self.now, account, amount)
        self.points = _total(self.start, self.now, self.score)
        gain = self.points - before
        self.moves.append({"id": f"{kind}:{account}:{len(self.moves)}", "kind": kind, "account": account, "title": title,
                           "why": why, "cost": amount, "when": when, "gain_high": round(gain),
                           "gain_low": round(gain * predictor.LOW_SHARE), "_cum": self.points})

    def best_step(self, budget):
        """The card payment that buys the most points per rupee within the budget."""
        best = None
        for c in domain.cards(self.now):
            options = {c["balance"] - c["limit"] * level // 100 for level in LEVELS}
            options.add(min(budget, c["balance"]))
            for amount in options:
                if amount <= 0 or amount > budget:
                    continue
                trial = copy.deepcopy(self.now)
                pay(trial, c["name"], amount)
                gain = _total(self.start, trial, self.score) - self.points
                if gain > .5 and (best is None or gain / amount > best[0] + 1e-12):
                    best = (gain / amount, c["name"], amount)
        return best and best[1:]

    def spend(self, budget, when):
        chosen = {}
        while budget > 0:
            step = self.best_step(budget)
            if not step:
                break
            name, amount = step
            trial = chosen.setdefault(name, 0)
            chosen[name] = trial + amount
            budget -= amount
            pay(self.now, name, amount)
            self.points = _total(self.start, self.now, self.score)
        # replay as one move per card, in the order first chosen
        self.now, self.points = copy.deepcopy(self.base), self.base_points
        for name, amount in chosen.items():
            card = next(a for a in self.now["accounts"] if a["name"] == name)
            after = domain.pct(card["balance"] - amount, card["limit"])
            self.add("util", name, f"Pay ₹{amount:,} extra on {name}",
                     f"After this month's dues, takes it from {domain.pct(card['balance'], card['limit']):g}% to {after:g}% of its limit.", amount, when)
        return budget


def moves(data, score=None):
    """Ordered moves: clear overdue, protect with minimums, then extra card payments."""
    route = _Route(data, score)
    pot = max(0, data["cash"] - data["essentials"] - data["buffer"])
    extra = domain.safe_budget(data)
    for a in sorted(data["accounts"], key=lambda a: -(a["overdue"] or 0)):
        if a["overdue"]:
            cost = a["overdue"] if a["balance"] is None else min(a["overdue"], a["balance"])
            route.add("overdue", a["name"], f"Clear ₹{cost:,} overdue on {a['name']}",
                      "An unpaid amount past its due date weighs more than anything else.", cost,
                      "now" if cost <= pot else "later")
            pot = max(0, pot - cost)
    for a in route.now["accounts"]:
        if a["status"] != "closed" and a["min_due"]:
            amount = a["min_due"] if a["balance"] is None else min(a["min_due"], a["balance"])
            if amount:
                route.add("due", a["name"], f"Pay the ₹{amount:,} due on {a['name']}",
                          "Paying on time protects the score you already have.", amount, "now" if amount <= pot else "later")
                pot = max(0, pot - amount)
    route.base, route.base_points = copy.deepcopy(route.now), route.points
    route.spend(extra, "now")
    # what is still needed to bring every card within the guideline
    for c in domain.cards(route.now):
        need = c["balance"] - c["limit"] * domain.GUIDE // 100
        if need > 0:
            route.add("util", c["name"], f"Later: ₹{need:,} more on {c['name']}",
                      f"Brings it down to {domain.GUIDE}% of its limit.", need, "later")
    return route.moves


def outlook(data, items, score, months=6):
    """Cumulative waypoints for the route chart, ending with months of on-time payment."""
    points, out = 0.0, []
    for m in items:
        points = m.pop("_cum")
        out.append({"label": m["title"], "when": m["when"], "low": round(points * predictor.LOW_SHARE), "high": round(points)})
    habit = min(predictor.ON_TIME_MAX, months * predictor.ON_TIME)
    if score is not None:
        habit *= min(1, max(0, 900 - score) / predictor.HEADROOM)
    points += habit
    out.append({"label": f"Pay on time for {months} months", "when": "habit",
                "low": round(points * predictor.LOW_SHARE), "high": round(points)})
    return out


def corrected(data, account, field, expected):
    """The profile if a disputed value were confirmed as `expected`; None if it cannot be modelled."""
    value = str(expected).strip().lower()
    if not field or not value or (field != "status" and not value.isdigit()):
        return None
    after = copy.deepcopy(data)
    for a in after["accounts"]:
        if a["name"] == account:
            a[field] = value if field == "status" else int(value)
            return after


def payoff(data, monthly, strategy="avalanche", limit=600):
    """Month by month: interest, then minimums, then everything left on one target account."""
    debts = [dict(a) for a in data["accounts"] if a["status"] != "closed" and a["balance"]]
    start = sum(d["balance"] for d in debts)
    order = (lambda d: (-(d["apr"] or 0), d["balance"])) if strategy == "avalanche" else (lambda d: (d["balance"], -(d["apr"] or 0)))
    interest, series, closed_at = 0.0, [round(start)], []
    for month in range(1, limit + 1):
        for d in debts:
            charge = d["balance"] * (d["apr"] or 0) / 1200
            d["balance"] += charge
            interest += charge
        left = monthly if strategy != "minimum" else float("inf")
        for d in debts:
            due = max(d["min_due"] or 0, 0)
            paid = min(due, d["balance"], left)
            d["balance"] -= paid
            left -= paid
        if strategy != "minimum":
            for d in sorted((d for d in debts if d["balance"] > 0), key=order):
                paid = min(left, d["balance"])
                d["balance"] -= paid
                left -= paid
        for d in debts:
            if d["balance"] < 1 and d["name"] not in [c["name"] for c in closed_at]:
                d["balance"] = 0
                closed_at.append({"name": d["name"], "month": month})
        total = sum(d["balance"] for d in debts)
        series.append(round(total))
        if total <= 0:
            return {"months": month, "interest": round(interest), "series": series, "closed": closed_at}
        if total > start * 3:
            break
    return {"months": None, "interest": None, "series": series[:121], "closed": closed_at}


def plan_payoff(data, monthly):
    debts = [a for a in data["accounts"] if a["status"] != "closed" and a["balance"]]
    needed = sum(min(a["min_due"] or 0, a["balance"]) for a in debts)
    if monthly < needed:
        raise ValueError(f"The minimum dues alone are ₹{needed:,} a month. Enter at least that.")
    return {"monthly": monthly, "minimums": needed, "total_debt": sum(a["balance"] for a in debts),
            "rates_missing": [a["name"] for a in debts if a["apr"] is None],
            "dues_missing": [a["name"] for a in debts if not a["min_due"]],
            "avalanche": payoff(data, monthly, "avalanche"), "snowball": payoff(data, monthly, "snowball"),
            "minimum_only": payoff(data, monthly, "minimum")}
