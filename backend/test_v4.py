import httpx
import test_app
import assistant

CARD = dict(name="Card A", type="card", limit=100000, balance=75000, overdue=0, min_due=3000, disputed=True)
BODY = dict(report_date="2026-10-01", cash=20000, essentials=0, buffer=0, accounts=[CARD])

def test_dispute_roadmap_verification_and_estimator():
    a = test_app.signup("i@x.in")
    assert a.post("/api/reports", json={**BODY, "accounts": [{**CARD, "limit": 0}]}).status_code == 422
    a.post("/api/reports", json=BODY)
    d = dict(account="Card A", status="filed", filed_on="2026-10-02", field="balance", expected="60000")
    assert a.put("/api/disputes", json=d).status_code == 200
    a.put("/api/disputes", json={**d, "status": "resolved"})
    check = lambda: a.get("/api/disputes").json()[0]["verification"]
    action = lambda: next(x for x in a.get("/api/dashboard").json()["actions"] if x["key"] == "dispute:Card A")
    assert check() == "Awaiting a newer report" and not action()["done"]
    a.post("/api/reports", json=BODY)  # same date is not proof
    assert check() == "Awaiting a newer report"
    other = {**CARD, "name": "Card B", "disputed": False}
    a.post("/api/reports", json={**BODY, "report_date": "2026-10-20", "accounts": [other]})
    assert "not in the newer report" in check() and not action()["done"]
    a.post("/api/reports", json={**BODY, "report_date": "2026-11-01", "accounts": [{**CARD, "balance": 60000, "disputed": False}]})
    assert check() == "Correction verified in report" and action()["done"]

def test_gemini_failure_is_reported(monkeypatch):
    def fail(contents):
        req = httpx.Request("POST", "http://x")
        raise httpx.HTTPStatusError("x", request=req, response=httpx.Response(429, request=req, json={"error": {"message": "Quota for secret-key"}}))
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key")
    monkeypatch.setattr(assistant, "call_gemini", fail)
    info = assistant.answer("hello", [])["diagnostics"]
    assert "quota exceeded" in info["error"] and "secret-key" not in info["error"] and not info["api_ok"]
    assert assistant.hide("Balance of A", {"A": "Entity1"}) == "Balance of A"
