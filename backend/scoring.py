"""Persistent predicted score: actual score anchor + recorded activity + newer reports."""
import copy
from datetime import date
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Column, Integer, String, select
from sqlalchemy.orm import Session
import domain, predictor, verification
from planner import pay as apply_payment

def register(app, Base, db, user_id, history, Dispute):
    class Ledger(Base):
        __tablename__ = "ledger"
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, index=True)
        report_id = Column(Integer)
        account = Column(String)
        amount = Column(Integer)
        paid_on = Column(String)
        due_date = Column(String)

    class Anchor(Base):
        __tablename__ = "score_anchors"
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, index=True)
        data = Column(JSON)

    class Prediction(Base):
        __tablename__ = "predictions"
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, index=True)
        data = Column(JSON)

    def mine(s, model, uid):
        return s.scalars(select(model).where(model.user_id == uid).order_by(model.id)).all()

    def profile(s, uid):
        """Latest report plus payments recorded against it and lender-confirmed corrections awaiting a report."""
        rows = history(s, uid)
        if not rows:
            return None
        data = copy.deepcopy(rows[-1].data)
        for e in mine(s, Ledger, uid):
            if e.report_id == rows[-1].id:
                apply_payment(data, e.account, e.amount)
        for d in s.scalars(select(Dispute).where(Dispute.user_id == uid)):
            v = d.data
            if v["status"] == "lender_resolved" and v.get("field") and v.get("expected") and verification.check(d.account, v, rows) == "Awaiting a newer report":
                for a in data["accounts"]:
                    if a["name"] == d.account:
                        a[v["field"]] = v["expected"].strip().lower() if v["field"] == "status" else int(v["expected"])
        return data

    def current(s, uid):
        anchors = mine(s, Anchor, uid)
        if not anchors:
            return None
        anchor, rows = anchors[-1].data, history(s, uid)
        now = profile(s, uid)
        start = anchor["profile"] or (rows[0].data if rows else None)
        events = [(e.due_date, e.paid_on) for e in mine(s, Ledger, uid) if e.due_date and e.id > anchor["after"]]
        items = predictor.factors(start, now, events, anchor["score"]) if start and now else []
        return {**predictor.predict(anchor["score"], items), "anchor": anchor["score"]}

    def save(s, uid):
        result = current(s, uid)
        stored = mine(s, Prediction, uid)
        if result and (not stored or stored[-1].data != result):
            s.add(Prediction(user_id=uid, data=result))
            s.commit()
        return result

    def on_score(s, uid, score):
        before = current(s, uid)
        ledger = mine(s, Ledger, uid)
        s.add(Anchor(user_id=uid, data={"score": score, "profile": profile(s, uid), "before": before and [before["low"], before["high"]],
                                        "after": ledger[-1].id if ledger else 0, "version": predictor.VERSION}))

    def on_payment(s, uid, account, amount, paid_on, due_date=None):
        rows = history(s, uid)
        if rows and paid_on >= rows[-1].report_date:
            s.add(Ledger(user_id=uid, report_id=rows[-1].id, account=account, amount=amount, paid_on=paid_on, due_date=due_date))

    class Activity(BaseModel):
        account: str = Field(max_length=60)
        amount: int = Field(gt=0, le=10**10)
        paid_on: date

    @app.post("/api/activities")
    def record(body: Activity, uid: int = Depends(user_id), s: Session = Depends(db)):
        data, rows = profile(s, uid), history(s, uid)
        found = data and next((a for a in data["accounts"] if a["name"] == body.account), None)
        if not found or found["balance"] is None or body.amount > found["balance"]:
            raise HTTPException(422, "Choose an account with a known balance, and pay no more than it.")
        if body.paid_on > date.today() or str(body.paid_on) < rows[-1].report_date:
            raise HTTPException(422, "The payment date must be between your latest report date and today.")
        on_payment(s, uid, body.account, body.amount, str(body.paid_on))
        s.commit()
        save(s, uid)
        return {}

    @app.get("/api/activities")
    def activities(uid: int = Depends(user_id), s: Session = Depends(db)):
        return [{"id": e.id, "account": e.account, "amount": e.amount, "paid_on": e.paid_on} for e in mine(s, Ledger, uid)][::-1]

    @app.delete("/api/activities/{eid}")
    def undo(eid: int, uid: int = Depends(user_id), s: Session = Depends(db)):
        row = s.get(Ledger, eid)
        if not row or row.user_id != uid:
            raise HTTPException(404, "Activity not found.")
        s.delete(row)
        s.commit()
        return {}

    @app.get("/api/prediction")
    def prediction(uid: int = Depends(user_id), s: Session = Depends(db)):
        anchors = mine(s, Anchor, uid)
        return {"prediction": save(s, uid), "comparisons": [{"actual": a.data["score"], "predicted_before": a.data["before"]}
                                                           for a in anchors if a.data["before"]]}

    def scenario(s, uid, payments):
        data = profile(s, uid)
        result = domain.simulate(data, payments)
        now = current(s, uid)
        if now:
            after = copy.deepcopy(data)
            for name, amount in payments.items():
                for a in after["accounts"]:
                    if a["name"] == name:
                        a["balance"] -= amount
            change = predictor.factors(data, after, score=now["anchor"])
            low, high = predictor.span(change)
            result["prediction"] = {"current": now, "factors": change, "gain_low": low, "gain_high": high,
                                    "low": predictor.clamp(now["low"] + low), "high": predictor.clamp(now["high"] + high)}
        result["before"] = {"utilisation": domain.utilisation(data), "balances": {a["name"]: a["balance"] for a in data["accounts"]}}
        return result
    def ledger(s, uid):
        return mine(s, Ledger, uid)

    def comparisons(s, uid):
        return [{"actual": a.data["score"], "predicted_before": a.data["before"]} for a in mine(s, Anchor, uid) if a.data["before"]]
    return profile, scenario, on_score, on_payment, current, ledger, comparisons
