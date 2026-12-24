import os, subprocess, sys
from datetime import date, timedelta
import test_app

CARD = dict(name="Card A", type="card", limit=100000, balance=75000, overdue=0, min_due=3000, disputed=True)

def test_prediction_journey():
    a, b = test_app.signup("p@x.in"), test_app.signup("q@x.in")
    day = lambda n: str(date.today() - timedelta(days=n))
    report = lambda n, balance: a.post("/api/reports", json=dict(report_date=day(n), cash=60000, essentials=0, buffer=0,
                                        accounts=[{**CARD, "balance": balance}]))
    saved = lambda: a.get("/api/prediction").json()["prediction"]
    a.post("/api/scores", json={"score": 500}); report(10, 75000)
    assert (saved()["low"], saved()["high"]) == (500, 500)
    run = a.post("/api/simulate", json={"Card A": 45000}).json()["prediction"]
    assert run["high"] == 582 and saved()["high"] == 500
    assert a.post("/api/activities", json=dict(account="Card A", amount=45000, paid_on=day(0))).status_code == 200
    assert saved()["high"] == 582 and saved()["model_version"] == "exp-2.0"
    assert a.get("/api/dashboard").json()["utilisation"]["overall"] == 30.0  # 150 x (0.80 - 0.25) = +82
    entry = a.get("/api/activities").json()[0]["id"]
    assert b.delete(f"/api/activities/{entry}").status_code == 404 and b.get("/api/activities").json() == []
    out = subprocess.run([sys.executable, "-c", "import main\nfrom sqlalchemy import text\nprint(main.engine.connect().execute(text('select count(*) from ledger')).scalar())"],
                         env=os.environ, capture_output=True, text=True, check=True).stdout
    assert int(out) >= 1
    a.delete(f"/api/activities/{entry}")
    a.put("/api/disputes", json=dict(account="Card A", status="filed", filed_on=day(1), field="balance", expected="60000"))
    assert saved()["high"] == 500
    report(0, 60000)
    assert saved()["high"] > 500
    predicted = [saved()["low"], saved()["high"]]
    a.post("/api/scores", json={"score": 512})
    assert a.get("/api/prediction").json()["comparisons"][-1] == {"actual": 512, "predicted_before": predicted}
    assert saved()["high"] == 512
