from datetime import date, timedelta
import test_app
import planner, predictor


def card(name, balance, limit=100000, **kw):
    return dict(name=name, type="card", status="active", limit=limit, balance=balance, overdue=0, min_due=0,
                apr=None, disputed=False, **{}) | kw


def profile(*accounts, cash=60000):
    return {"cash": cash, "essentials": 0, "buffer": 0, "accounts": list(accounts), "enquiries": []}


def test_curve_is_monotonic_and_bounded():
    values = [predictor.curve(u) for u in range(0, 121)]
    assert values[0] == 1 and values[-1] == 0 and all(a >= b for a, b in zip(values, values[1:]))


def test_minimum_below_interest_never_clears():
    plan = planner.plan_payoff(profile(card("A", 50000, apr=40.0, min_due=1500)), 8000)
    assert plan["minimum_only"]["months"] is None and plan["avalanche"]["months"]


def test_gains_add_up_and_shrink_near_the_top():
    data = profile(card("A", 80000), card("B", 45000, overdue=5000, status="overdue", min_due=5000))
    items = planner.moves(data, 600)
    total = items[-1]["_cum"]
    assert total > 0 and abs(total - sum(m["gain_high"] for m in items)) <= len(items)
    assert items[0]["kind"] == "overdue"
    assert planner.moves(data, 850)[-1]["_cum"] < total
    assert sum(m["cost"] for m in items if m["when"] == "now") <= data["cash"]


def test_payoff_matches_hand_calculation():
    data = profile(card("A", 1000, apr=12.0, min_due=0))
    got = planner.payoff(data, 510)
    # month 1: 1000 + 10 interest - 510 = 500; month 2: 500 + 5 - 505 = 0
    assert (got["months"], got["interest"]) == (2, 15)
    two = profile(card("Cheap", 20000, apr=10.0, min_due=500), card("Costly", 50000, apr=40.0, min_due=2500))
    plan = planner.plan_payoff(two, 8000)
    assert plan["avalanche"]["interest"] <= plan["snowball"]["interest"] < plan["minimum_only"]["interest"]


def test_journey_guides_from_first_screen_to_proof():
    a = test_app.signup("journey@x.in")
    assert a.get("/api/journey").json()["stage"] == "score"
    a.post("/api/scores", json={"score": 642})
    assert a.get("/api/journey").json()["stage"] == "report"
    draft = a.get("/api/sample/demo_month1").json()
    first = str(date.today() - timedelta(days=30))
    assert a.post("/api/reports", json={**draft, "report_date": first, "cash": 60000, "essentials": 22000, "buffer": 5000}).status_code == 200
    j = a.get("/api/journey").json()
    assert j["next"]["move"]["kind"] == "overdue" and j["money"]["extra"] == 16600
    move = j["next"]["move"]
    body = dict(account=move["account"], amount=move["cost"], paid_on=str(date.today()))
    assert a.post("/api/activities", json=body).status_code == 200
    after = a.get("/api/journey").json()
    assert after["done"][0]["gain_high"] == move["gain_high"]
    assert after["prediction"]["high"] == 642 + move["gain_high"]
    assert after["next"]["move"]["kind"] != "overdue"
    # a payment the user recorded is not proof: the comparison reads saved reports only
    assert a.post("/api/reports", json={**draft, "report_date": str(date.today()), "cash": 60000, "essentials": 22000, "buffer": 5000}).status_code == 200
    a.post("/api/activities", json=dict(account="Travel Card", amount=3900, paid_on=str(date.today())))
    changes = a.get("/api/journey").json()["progress"]["changes"]
    assert all(c["balance_before"] == c["balance_after"] for c in changes)
    assert a.get("/api/payoff?monthly=30000").json()["avalanche"]["months"] > 0
    assert a.get("/api/payoff?monthly=10").status_code == 422
