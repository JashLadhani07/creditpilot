import os, subprocess, sys, time
import jwt
import test_app  # sets the test database
import main, views
from fastapi.testclient import TestClient

CARD = dict(name="A", type="card", limit=100000, balance=75000, overdue=0, min_due=3000, disputed=True)
BODY = dict(report_date="2026-10-01", cash=20000, essentials=0, buffer=0, accounts=[CARD])

def test_evidence_auth_and_simulator():
    a, b = test_app.signup("g@x.in"), test_app.signup("h@x.in")
    a.post("/api/reports", json=BODY)
    a.put("/api/disputes", json={"account": "A", "status": "draft"})
    up = lambda c, data: c.post("/api/evidence", files={"file": ("../r.pdf", data)}, data={"account": "A"})
    assert up(a, b"%PDF test").status_code == 200
    assert up(a, b"MZ exe").status_code == 422
    assert up(b, b"%PDF test").status_code == 422
    item = a.get("/api/evidence?account=A").json()[0]
    assert item["filename"] == "r.pdf" and a.get(f"/api/evidence/{item['id']}").content == b"%PDF test"
    assert b.get(f"/api/evidence/{item['id']}").status_code == 404
    assert b.delete(f"/api/evidence/{item['id']}").status_code == 404
    assert a.delete(f"/api/evidence/{item['id']}").status_code == 200
    for bad in (-1, 100.5, 17001):
        assert a.post("/api/simulate", json={"A": bad}).status_code == 422
    assert a.post("/api/simulate", json={"A": 17000}).json()["remaining"] == 0
    actions = a.get("/api/dashboard").json()["actions"]
    assert [x["priority"] for x in actions] == list(range(1, len(actions) + 1))
    text = a.post("/api/assistant", json={"question": "List every account"}).json()["answer"]
    assert "| A | Card |" in text and "₹75,000" in text and "min_due" not in text
    assert views.inr(12345678) == "₹1,23,45,678"

def test_protected_routes_and_expiry():
    c = TestClient(main.app)
    for method, path in [("get", "/api/dashboard"), ("get", "/api/history"), ("get", "/api/disputes"),
                         ("get", "/api/evidence/1"), ("delete", "/api/evidence/1"), ("delete", "/api/reports/1"),
                         ("get", "/api/disputes/letter?account=A")]:
        assert getattr(c, method)(path).status_code == 401, path
    c.cookies.set("token", jwt.encode({"sub": "1", "exp": int(time.time()) - 5}, main.SECRET, "HS256"))
    assert c.get("/api/dashboard").status_code == 401

def test_data_survives_restart_from_any_folder(tmp_path):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 'sub' / 'p.db').as_posix()}", "PYTHONPATH": os.getcwd()}
    run = lambda code: subprocess.run([sys.executable, "-c", "import main\nfrom sqlalchemy.orm import Session\n" + code],
                                      env=env, cwd=tmp_path, capture_output=True, text=True, check=True).stdout
    run("s=Session(main.engine); s.add(main.Report(user_id=1, report_date='2026-01-01', data={})); s.commit()")
    assert run("print(Session(main.engine).query(main.Report).count())").strip() == "1"
