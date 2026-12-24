"""One endpoint that answers: where am I, what next, and what does each move do?"""
import copy, io
from datetime import date
import pdfplumber
from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
import domain, planner, predictor, verification

SAMPLES = {"demo_month1", "demo_month2", "sample_month1", "sample_month2"}


def register(app, db, user_id, history, Dispute, Done, proofs, profile, current, ledger, comparisons, parse_lines):
    def disputes_of(s, uid, data, rows, score):
        out = []
        for d in s.scalars(select(Dispute).where(Dispute.user_id == uid)):
            v = d.data
            result = verification.check(d.account, v, rows)
            after = planner.corrected(data, d.account, v.get("field"), v.get("expected", ""))
            gain = predictor.span(predictor.factors(data, after, score=score)) if after else None
            out.append({"account": d.account, "status": v["status"], "verification": result,
                        "verified": result.startswith("Correction verified"), "if_confirmed": gain})
        return out

    def done_moves(s, uid, rows, score):
        """Payments recorded since the latest report, each with what it changed."""
        data, out = copy.deepcopy(rows[-1].data), []
        for e in ledger(s, uid):
            if e.report_id != rows[-1].id:
                continue
            before = copy.deepcopy(data)
            planner.pay(data, e.account, e.amount)
            low, high = predictor.span(predictor.factors(before, data, score=score))
            out.append({"id": e.id, "account": e.account, "amount": e.amount, "paid_on": e.paid_on,
                        "gain_low": low, "gain_high": high})
        return out

    @app.get("/api/journey")
    def journey(uid: int = Depends(user_id), s: Session = Depends(db)):
        rows = history(s, uid)
        estimate = current(s, uid)
        score = estimate["anchor"] if estimate else None
        base = {"score": score, "prediction": estimate, "comparisons": comparisons(s, uid), "today": str(date.today())}
        if not rows:
            return {**base, "latest": None, "stage": "report" if score else "score"}
        data = profile(s, uid)
        items = planner.moves(data, score)
        path = planner.outlook(data, items, score)
        disputes = disputes_of(s, uid, data, rows, score)
        known = {d["account"] for d in disputes}
        flagged = [a["name"] for a in data["accounts"] if a["disputed"] and a["name"] not in known]
        pot = data["cash"] - data["essentials"] - data["buffer"]
        missing = domain.missing_dues(data)
        first = next((m for m in items if m["when"] == "now"), None)
        step = ({"kind": "score"} if score is None else {"kind": "fix", "names": missing} if missing
                else {"kind": "shortfall", "short": domain.dues(data) - max(0, pot)} if pot < domain.dues(data)
                else {"kind": "move", "move": first} if first
                else {"kind": "dispute", "account": flagged[0]} if flagged else {"kind": "prove"})
        return {**base, "latest": data, "report_date": rows[-1].report_date, "reports": len(rows), "stage": "path",
                "next": step, "moves": items, "path": path, "done": done_moves(s, uid, rows, score),
                "money": {"cash": data["cash"], "essentials": data["essentials"], "buffer": data["buffer"],
                          "dues": domain.dues(data), "extra": domain.safe_budget(data), "short": max(0, domain.dues(data) - pot)},
                "utilisation": domain.utilisation(data), "issues": domain.issues(data),
                "disputes": disputes, "to_dispute": flagged, "proofs": proofs(s, uid, rows[-1]),
                "progress": domain.compare(rows[-2].data, rows[-1].data) if len(rows) > 1 else None,
                "enquiry_cost": predictor.ENQUIRY}

    @app.get("/api/payoff")
    def payoff(monthly: int, uid: int = Depends(user_id), s: Session = Depends(db)):
        data = profile(s, uid)
        if not data:
            raise HTTPException(404, "Add a report first.")
        if not 0 < monthly <= 10**9:
            raise HTTPException(422, "Enter a monthly amount above 0.")
        try:
            return planner.plan_payoff(data, monthly)
        except ValueError as e:
            raise HTTPException(422, str(e))

    @app.get("/api/model")
    def model():
        """Everything behind the score estimate, so it can be shown and questioned."""
        return {"version": predictor.VERSION, "budget": predictor.BUDGET, "curve": predictor.CURVE,
                "overall_weight": predictor.OVERALL_WEIGHT, "recovery": predictor.RECOVERY,
                "low_share": predictor.LOW_SHARE, "headroom": predictor.HEADROOM, "on_time": predictor.ON_TIME,
                "on_time_max": predictor.ON_TIME_MAX, "enquiry": predictor.ENQUIRY, "late": predictor.LATE}

    @app.get("/api/sample/{name}")
    def sample(name: str, uid: int = Depends(user_id)):
        """A bundled synthetic PDF, read by the same parser as an upload."""
        from make_samples import path_of
        if name not in SAMPLES:
            raise HTTPException(404, "Unknown sample.")
        with pdfplumber.open(path_of(name)) as pdf:
            return parse_lines("\n".join(p.extract_text() or "" for p in pdf.pages))
