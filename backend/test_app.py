import os, subprocess, sys
os.environ["DATABASE_URL"] = "sqlite:///test.db"
if os.path.exists("test.db"): os.remove("test.db")
from fastapi.testclient import TestClient
from main import app

def signup(email):
    c = TestClient(app)
    assert c.post("/api/register", json={"email": email, "password": "password123"}).status_code == 200
    return c

def test_full_journey_and_isolation():
    subprocess.run([sys.executable, "make_samples.py"], check=True)
    a, b = signup("a@x.in"), signup("b@x.in")
    for month, expected in [(1, 75.0), (2, 60.0)]:
        with open(f"sample_month{month}.pdf", "rb") as f:
            draft = a.post("/api/parse", files={"file": f}).json()
        body = {**draft, "source": "pdf", "report_date": f"2026-{month + 9}-01",
                "cash": 45000, "essentials": 15000, "buffer": 3000}
        assert a.post("/api/reports", json=body).status_code == 200
        d = a.get("/api/dashboard").json()
        assert d["utilisation"]["cards"]["Card A"] == expected
        if month == 1:
            assert d["safe_budget"] == 15000
            for pay in [{"Card A": 15000}, {"Card B": 15000}, {"Card A": 7500, "Card B": 7500}]:
                assert a.post("/api/simulate", json=pay).json()["utilisation"]["overall"] == 40.0
            assert a.post("/api/simulate", json={"Card A": 15001}).status_code == 422
            assert a.put("/api/actions", json={"key": "util:Card A", "done": True}).status_code == 200
            assert a.get("/api/dashboard").json()["actions"][0]["done"]
    assert d["progress"]["checks"][0]["state"] == "Still present"
    assert b.get("/api/dashboard").json() == {"latest": None}
    assert TestClient(app).get("/api/dashboard").status_code == 401

def test_blank_value_is_not_reported_as_resolved():
    import domain
    card = dict(name="A", type="card", status="active", limit=100, balance=80, overdue=None, min_due=None, apr=None, disputed=False)
    old = {"accounts": [card], "enquiries": []}
    new = {"accounts": [{**card, "limit": None}], "enquiries": []}
    assert domain.compare(old, new)["checks"][0]["state"].startswith("Cannot verify")

def test_proof_dispute_assistant_and_isolation(monkeypatch):
    import assistant
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    a, b = signup("c@x.in"), signup("d@x.in")
    card = dict(name="Secret Bank", type="card", limit=100000, balance=75000, overdue=0, min_due=0, disputed=True)
    body = dict(report_date="2026-10-01", cash=0, essentials=0, buffer=0, accounts=[card])
    a.post("/api/reports", json=body)
    a.put("/api/actions", json={"key": "util:Secret Bank", "done": True})
    a.post("/api/reports", json={**body, "report_date": "2026-11-01", "accounts": [{**card, "balance": 60000}]})
    assert a.get("/api/dashboard").json()["proofs"][0]["result"] == "Improved"
    assert a.put("/api/disputes", json={"account": "Secret Bank", "status": "draft"}).status_code == 200
    assert b.get("/api/disputes").json() == []
    assert b.put("/api/disputes", json={"account": "Secret Bank", "status": "draft"}).status_code == 422
    assert "Secret" not in b.post("/api/assistant", json={"question": "what are my issues"}).text
    sent = []
    def fake(contents):
        sent.append(str(contents))
        if len(sent) == 1:
            return {"parts": [{"functionCall": {"name": "get_issues", "args": {}}}]}
        return {"parts": [{"text": "Fix Entity1"}]}
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(assistant, "call_gemini", fake)
    assert a.post("/api/assistant", json={"question": "Secret Bank?"}).json()["answer"] == "Fix Secret Bank"
    assert "Secret" not in "".join(sent)

def test_extract_letter_history_isolation_and_lockout():
    from extract import extract
    got = extract("Member Name: HDFC Bank\nAccount Type: Credit Card\nCredit Limit: 1,00,000\nCurrent Balance: 40,000")["accounts"][0]
    assert (got["type"], got["limit"], got["balance"], got["overdue"]) == ("card", 100000, 40000, None)
    a, b = signup("e@x.in"), signup("f@x.in")
    card = dict(name="A", type="card", limit=100, balance=90, overdue=0, min_due=0, disputed=True)
    a.post("/api/reports", json=dict(report_date="2026-10-01", cash=0, essentials=0, buffer=0, accounts=[card]))
    a.put("/api/disputes", json={"account": "A", "status": "draft", "problem": "Wrong balance"})
    assert "Wrong balance" in a.get("/api/disputes/letter?account=A").json()["text"]
    rid = a.get("/api/history").json()[0]["id"]
    assert b.get("/api/history").json() == []
    assert b.delete(f"/api/reports/{rid}").status_code == 404
    assert b.get("/api/disputes/letter?account=A").status_code == 422
    for _ in range(5):
        b.post("/api/login", json={"email": "e@x.in", "password": "wrongpass1"})
    assert b.post("/api/login", json={"email": "e@x.in", "password": "password123"}).status_code == 429
