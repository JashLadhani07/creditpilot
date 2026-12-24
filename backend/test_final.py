from datetime import date, timedelta
import test_app

CARD = dict(name="Card A", type="card", limit=100000, balance=75000, overdue=0, min_due=3000)

def test_tracker_reminders_decision_and_assistant(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    a, b = test_app.signup("j@x.in"), test_app.signup("k@x.in")
    assert a.get("/api/tracker").json()["baseline"] is None
    assert a.post("/api/scores", json={"score": 901}).status_code == 422
    a.post("/api/scores", json={"score": 700}); a.post("/api/scores", json={"score": 720})
    a.post("/api/reports", json=dict(report_date="2026-10-01", cash=20000, essentials=2000, buffer=0, accounts=[CARD]))
    due = date.today() + timedelta(days=2)
    body = dict(account="Card A", due_date=str(due), min_due=3000, outstanding=75000)
    assert a.post("/api/reminders", json=body).status_code == 200
    assert a.get("/api/dashboard").json()["actions"][0]["kind"] == "due"
    rid = a.get("/api/reminders").json()["reminders"][0]["id"]
    paid = dict(amount=3000, paid_on=str(date.today()))
    assert b.post(f"/api/reminders/{rid}/pay", json=paid).status_code == 404
    assert b.delete(f"/api/reminders/{rid}").status_code == 404
    assert a.post(f"/api/reminders/{rid}/pay", json=paid).status_code == 200
    state = a.get("/api/reminders").json()
    assert state["reminders"][0]["due_date"] > str(due) and not state["payments"][0]["late"]
    t = a.get("/api/tracker").json()
    assert (t["baseline"], t["latest"], t["change"], t["outlook"]) == (700, 720, 20, "Potentially positive")
    assert b.get("/api/tracker").json()["activities"] == [] and b.get("/api/reminders").json()["payments"] == []
    ask = dict(account="Card A", cash=20000, essentials=2000, buffer=0, min_due=3000, outstanding=75000, apr=36)
    r = a.post("/api/decide", json=ask).json()
    assert r["recommended"] == 18000 and r["options"][0]["interest"] == 2160
    assert a.post("/api/decide", json={**ask, "cash": 3000}).json()["recommended"] == 1000
    for question, expected in [("Analyse my latest credit report", "Issues to address"), ("List all my accounts and their balances", "Outstanding"),
                               ("Which account should I prioritise?", "Issues to address"), ("Can I afford to pay more than the minimum?", "Payment advice"),
                               ("What changed between my previous and latest report?", "second report"), ("What actions should I take next?", "Issues to address")]:
        assert expected in a.post("/api/assistant", json={"question": question}).json()["answer"], question
    assert a.get("/api/diagnostics").json()["error"] == "No API key"

def test_retrieval_finds_the_right_source():
    import rag
    assert "Dispute" in rag.search("how do I dispute a wrong entry")["results"][0]["text"] + rag.search("dispute an incorrect entry")["results"][1]["text"]
