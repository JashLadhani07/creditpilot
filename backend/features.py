"""Score tracker, reminders, payment history and payment advice."""
import calendar
from datetime import date
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, Integer, String, select
from sqlalchemy.orm import Session
import domain, payment, verification

def next_month(d, day):
    y, m = d.year + d.month // 12, d.month % 12 + 1
    return date(y, m, min(day, calendar.monthrange(y, m)[1]))

def register(app, Base, db, user_id, history, Dispute, on_score, on_payment):
    class Score(Base):
        __tablename__ = "score_entries"
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, index=True)
        score = Column(Integer)
        recorded_on = Column(String)

    class Reminder(Base):
        __tablename__ = "reminders"
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, index=True)
        account = Column(String)
        due_date = Column(String)
        due_day = Column(Integer)
        min_due = Column(Integer)
        outstanding = Column(Integer)
        recurring = Column(Boolean)

    class Payment(Base):
        __tablename__ = "payments"
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, index=True)
        account = Column(String)
        amount = Column(Integer)
        due_date = Column(String)
        paid_on = Column(String)

    def mine(s, model, uid):
        return s.scalars(select(model).where(model.user_id == uid).order_by(model.id)).all()

    def reminder_view(r):
        days = (date.fromisoformat(r.due_date) - date.today()).days
        state = "Overdue" if days < 0 and r.min_due else "Due soon" if days <= 7 and r.min_due else "Upcoming"
        return {"id": r.id, "account": r.account, "due_date": r.due_date, "min_due": r.min_due,
                "outstanding": r.outstanding, "recurring": r.recurring, "state": state, "days": days}

    class ScoreIn(BaseModel):
        score: int = Field(ge=300, le=900)

    class ReminderIn(BaseModel):
        account: str = Field(min_length=1, max_length=60)
        due_date: date
        min_due: int = Field(ge=0, le=10**10)
        outstanding: int = Field(ge=0, le=10**10)
        recurring: bool = True

    class PayIn(BaseModel):
        amount: int = Field(gt=0, le=10**10)
        paid_on: date

    class DecideIn(BaseModel):
        account: str = Field(max_length=60)
        cash: int = Field(ge=0)
        essentials: int = Field(ge=0)
        buffer: int = Field(ge=0)
        min_due: int = Field(ge=0)
        outstanding: int = Field(ge=0)
        statement: int | None = Field(default=None, ge=0)
        apr: float | None = Field(default=None, ge=0, le=100)
        custom: int | None = Field(default=None, ge=0)

    @app.post("/api/scores")
    def add_score(body: ScoreIn, uid: int = Depends(user_id), s: Session = Depends(db)):
        on_score(s, uid, body.score)
        s.add(Score(user_id=uid, score=body.score, recorded_on=str(date.today())))
        s.commit()
        return {}

    @app.get("/api/tracker")
    def tracker(uid: int = Depends(user_id), s: Session = Depends(db)):
        rows = history(s, uid)
        entries = [(e.recorded_on, e.score) for e in mine(s, Score, uid)]
        actual = entries
        base = entries[0][1] if entries else None
        activities = []
        def note(effect, text):
            activities.append({"effect": effect, "text": text})
        if len(rows) > 1:
            old, new = rows[0].data, rows[-1].data
            for label, value in [("Card utilisation", lambda d: domain.utilisation(d)["overall"]),
                                 ("Overdue amount", lambda d: sum(a["overdue"] or 0 for a in d["accounts"])),
                                 ("Outstanding dues", domain.dues)]:
                a, b = value(old), value(new)
                if a is not None and b is not None and a != b:
                    note("positive" if b < a else "negative", f"{label} {'reduced' if b < a else 'increased'} since your first report")
        for p in mine(s, Payment, uid):
            late = p.paid_on > p.due_date
            note("negative" if late else "positive", f"{p.account}: payment of ₹{p.amount:,} recorded {'late' if late else 'on time'}")
        for d in mine_disputes(s, uid):
            if verification.check(d.account, d.data, rows).startswith("Correction verified"):
                note("positive", f"{d.account}: correction verified in a later report")
            elif d.data["status"] in ("resolved", "lender_resolved"):
                note("uncertain", f"{d.account}: marked resolved, not yet verified")
        effects = {a["effect"] for a in activities}
        outlook = ("Uncertain (mixed activity)" if {"positive", "negative"} <= effects else "Potentially positive" if "positive" in effects
                   else "Potentially negative" if "negative" in effects else "Uncertain")
        return {"baseline": base, "latest": actual[-1][1] if actual else base, "updated": actual[-1][0] if actual else None,
                "change": actual[-1][1] - base if base and actual else None, "outlook": outlook, "activities": activities[-6:]}

    def mine_disputes(s, uid):
        return s.scalars(select(Dispute).where(Dispute.user_id == uid)).all()

    @app.get("/api/reminders")
    def reminders(uid: int = Depends(user_id), s: Session = Depends(db)):
        return {"reminders": sorted(map(reminder_view, mine(s, Reminder, uid)), key=lambda r: r["due_date"]),
                "payments": [{"id": p.id, "account": p.account, "amount": p.amount, "paid_on": p.paid_on,
                              "late": p.paid_on > p.due_date} for p in mine(s, Payment, uid)][::-1]}

    @app.post("/api/reminders")
    def save_reminder(body: ReminderIn, uid: int = Depends(user_id), s: Session = Depends(db)):
        if body.min_due > body.outstanding:
            raise HTTPException(422, "Minimum due cannot exceed the outstanding amount.")
        row = next((r for r in mine(s, Reminder, uid) if r.account == body.account), None) or Reminder(user_id=uid)
        for k, v in body.model_dump(mode="json").items():
            setattr(row, k, v)
        row.due_day = body.due_date.day
        s.add(row)
        s.commit()
        return {}

    def owned(s, uid, rid):
        row = s.get(Reminder, rid)
        if not row or row.user_id != uid:
            raise HTTPException(404, "Reminder not found.")
        return row

    @app.post("/api/reminders/{rid}/pay")
    def pay(rid: int, body: PayIn, uid: int = Depends(user_id), s: Session = Depends(db)):
        r = owned(s, uid, rid)
        if body.paid_on > date.today() or body.amount > r.outstanding:
            raise HTTPException(422, "Payment cannot be future-dated or exceed the outstanding amount.")
        s.add(Payment(user_id=uid, account=r.account, amount=body.amount, due_date=r.due_date, paid_on=str(body.paid_on)))
        on_payment(s, uid, r.account, body.amount, str(body.paid_on), r.due_date)
        r.outstanding -= body.amount
        covered = body.amount >= r.min_due
        r.min_due = max(0, r.min_due - body.amount)
        if covered and r.recurring and r.outstanding:
            r.due_date = str(next_month(date.fromisoformat(r.due_date), r.due_day))
        elif covered and not r.recurring:
            s.delete(r)
        s.commit()
        return {}

    @app.delete("/api/reminders/{rid}")
    def remove(rid: int, uid: int = Depends(user_id), s: Session = Depends(db)):
        s.delete(owned(s, uid, rid))
        s.commit()
        return {}

    @app.post("/api/decide")
    def decide(body: DecideIn, uid: int = Depends(user_id), s: Session = Depends(db)):
        if body.min_due > body.outstanding or max(body.statement or 0, body.custom or 0) > body.outstanding:
            raise HTTPException(422, "Minimum, statement and custom amounts cannot exceed the outstanding balance.")
        rows = history(s, uid)
        return payment.decide(rows[-1].data if rows else None, **body.model_dump())

    def due_actions(s, uid):
        return [{"key": f"due:{v['id']}", "kind": "due", "severity": 1, "dispute": True, "done": False,
                 "title": f"{v['state']}: pay {v['account']}", "why": f"Minimum ₹{v['min_due']:,} due on {v['due_date']}. Record it under Payments."}
                for v in map(reminder_view, mine(s, Reminder, uid)) if v["state"] != "Upcoming"]
    return due_actions
