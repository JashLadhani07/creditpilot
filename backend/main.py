import hashlib, hmac, io, json, os, re, secrets, time
from datetime import date
from typing import Literal
import jwt, pdfplumber
from fastapi import Cookie, Depends, FastAPI, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import JSON, LargeBinary, Column, Integer, String, create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, declarative_base
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from dotenv import load_dotenv
HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")
import assistant, domain
from extract import extract
import features, journey, scoring, verification

FAILS = {}
if os.getenv("COOKIE_SECURE") == "1" and not os.getenv("SECRET_KEY"):
    raise RuntimeError("Set SECRET_KEY in production")
SECRET = os.getenv("SECRET_KEY") or secrets.token_hex(32)
URL = os.getenv("DATABASE_URL", f"sqlite:///{(HERE / 'creditpath.db').as_posix()}")
if URL.startswith("sqlite:///"):
    Path(URL[10:]).parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(URL.replace("postgres://", "postgresql://").replace("postgresql://", "postgresql+psycopg://"), pool_pre_ping=True)
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    password = Column(String, nullable=False)

class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    report_date = Column(String, nullable=False)
    data = Column(JSON, nullable=False)

class Done(Base):
    __tablename__ = "done_actions"
    user_id = Column(Integer, primary_key=True)
    key = Column(String, primary_key=True)

Base.metadata.create_all(engine)
app = FastAPI(title="CredPilot")
Money = Field(default=None, ge=0, le=10**10)

class Account(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    type: Literal["card", "loan"]
    status: Literal["active", "overdue", "closed"] = "active"
    limit: int | None = Money
    balance: int | None = Money
    overdue: int | None = Money
    min_due: int | None = Money
    apr: float | None = Field(default=None, ge=0, le=100)
    disputed: bool = False

    @model_validator(mode="after")
    def card_limit(self):
        if self.type == "card" and self.limit == 0:
            raise ValueError("A card limit cannot be 0. Leave it blank if unknown.")
        return self

class Enquiry(BaseModel):
    lender: str = Field(min_length=1, max_length=60)
    recognised: bool = True

class Snapshot(BaseModel):
    report_date: date
    source: Literal["manual", "pdf"] = "manual"
    cash: int = Field(ge=0)
    essentials: int = Field(ge=0)
    buffer: int = Field(ge=0)
    accounts: list[Account] = Field(min_length=1, max_length=50)
    enquiries: list[Enquiry] = Field(default=[], max_length=50)
    credit_score: int | None = Field(default=None, ge=300, le=900)

class Login(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=120)
    password: str = Field(min_length=8, max_length=100)

def db():
    with Session(engine) as s:
        yield s

def digest(password, salt):
    return salt + ":" + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()

def user_id(token: str | None = Cookie(default=None)):
    try:
        return int(jwt.decode(token or "", SECRET, algorithms=["HS256"])["sub"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Please sign in.")

def sign_in(response, user):
    token = jwt.encode({"sub": str(user.id), "exp": int(time.time()) + 3600}, SECRET, "HS256")
    response.set_cookie("token", token, httponly=True, samesite="strict",
                        secure=os.getenv("COOKIE_SECURE") == "1", max_age=3600)
    return {"email": user.email}

@app.post("/api/register")
def register(body: Login, response: Response, s: Session = Depends(db)):
    user = User(email=body.email.lower(), password=digest(body.password, secrets.token_hex(16)))
    s.add(user)
    try:
        s.commit()
    except IntegrityError:
        raise HTTPException(409, "That email is already registered.")
    return sign_in(response, user)

@app.post("/api/login")
def login(body: Login, response: Response, s: Session = Depends(db)):
    key, now = body.email.lower(), time.time()
    recent = [t for t in FAILS.get(key, []) if now - t < 900]
    if len(recent) >= 5:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
    user = s.scalar(select(User).where(User.email == body.email.lower()))
    stored = user.password if user else "00" * 16 + ":x"
    if not hmac.compare_digest(stored, digest(body.password, stored.split(":")[0])):
        FAILS[key] = recent + [now]
        raise HTTPException(401, "Wrong email or password.")
    return sign_in(response, user)

@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie("token")
    return {}

def history(s, uid):
    return s.scalars(select(Report).where(Report.user_id == uid)
                     .order_by(Report.report_date, Report.id)).all()

def number(actions):
    n = 0
    for a in actions:
        n += not a["done"]
        a["priority"] = None if a["done"] else n
    return actions

@app.get("/api/dashboard")
def dashboard(uid: int = Depends(user_id), s: Session = Depends(db)):
    rows = history(s, uid)
    if not rows:
        return {"latest": None}
    data = profile(s, uid)
    done = set(s.scalars(select(Done.key).where(Done.user_id == uid)))
    return {"latest": data, "utilisation": domain.utilisation(data),
            "dues": domain.dues(data), "safe_budget": domain.safe_budget(data),
            "missing_dues": domain.missing_dues(data), "plan": domain.recommend(data),
            "proofs": proofs(s, uid, rows[-1]),
            "actions": number(due_actions(s, uid) + verification.roadmap([{**i, "done": i["key"] in done} for i in domain.issues(data)],
                list(s.scalars(select(Dispute).where(Dispute.user_id == uid))), rows)),
            "missing_limits": [a["name"] for a in data["accounts"] if a["type"] == "card" and a["status"] != "closed" and not a["limit"]],
            "progress": domain.compare(rows[-2].data, data) if len(rows) > 1 else None}

@app.post("/api/reports")
def save(body: Snapshot, uid: int = Depends(user_id), s: Session = Depends(db)):
    if len({a.name for a in body.accounts}) < len(body.accounts):
        raise HTTPException(422, "Give each account a different name.")
    if body.report_date > date.today():
        raise HTTPException(422, "Report date cannot be in the future.")
    s.add(Report(user_id=uid, report_date=str(body.report_date), data=body.model_dump(mode="json")))
    s.commit()
    return {}

class Toggle(BaseModel):
    key: str = Field(max_length=100)
    done: bool

@app.put("/api/actions")
def toggle(body: Toggle, uid: int = Depends(user_id), s: Session = Depends(db)):
    row = s.get(Done, (uid, body.key))
    if body.done and not row:
        s.add(Done(user_id=uid, key=body.key))
    elif not body.done and row:
        s.delete(row)
    rows = history(s, uid)
    if body.done and rows and not s.get(Proof, (uid, body.key)):
        kind, _, name = body.key.partition(":")
        a = next((x for x in rows[-1].data["accounts"] if x["name"] == name), None)
        field = {"util": "balance", "overdue": "overdue"}.get(kind)
        if a and field and a[field] is not None:
            target = a["limit"] * domain.GUIDE // 100 if kind == "util" else 0
            s.add(Proof(user_id=uid, key=body.key, report_id=rows[-1].id, report_date=rows[-1].report_date,
                        baseline=a[field], target=target))
    elif not body.done and s.get(Proof, (uid, body.key)):
        s.delete(s.get(Proof, (uid, body.key)))
    s.commit()
    return {}

@app.post("/api/simulate")
def run(payments: dict[str, int], uid: int = Depends(user_id), s: Session = Depends(db)):
    rows = history(s, uid)
    if not rows:
        raise HTTPException(404, "Add a report first.")
    try:
        return scenario(s, uid, payments)
    except ValueError as e:
        raise HTTPException(422, str(e))

def parse_lines(text):
    """Sample format: card|name|status|limit|balance|overdue|min_due[|interest %]   or   enquiry|lender"""
    accounts, enquiries = [], []
    for line in text.splitlines():
        p = [x.strip() for x in line.split("|")]
        if p[0] in ("card", "loan") and len(p) in (7, 8):
            nums = [None if x == "-" else int(x) for x in p[3:7]]
            row = dict(zip(["type", "name", "status", "limit", "balance", "overdue", "min_due"], p[:3] + nums))
            if len(p) == 8 and p[7] != "-":
                row["apr"] = float(p[7])
            accounts.append(row)
        elif p[0] == "enquiry" and len(p) == 2:
            enquiries.append({"lender": p[1], "recognised": True})
        elif p[0] in ("card", "loan", "enquiry"):
            raise ValueError("Malformed line")
    if not accounts:
        raise ValueError("No accounts found")
    return {"accounts": accounts, "enquiries": enquiries}

@app.post("/api/parse")
def parse(file: UploadFile, password: str = Form(""), uid: int = Depends(user_id)):
    raw = file.file.read(10_000_001)
    if len(raw) > 10_000_000 or not raw.startswith(b"%PDF"):
        raise HTTPException(422, "Upload a PDF under 10 MB.")
    try:
        with pdfplumber.open(io.BytesIO(raw), password=password) as pdf:
            pages = len(pdf.pages)
            text = "\n".join(p.extract_text() or "" for p in pdf.pages[:60])
    except Exception:
        raise HTTPException(422, "Could not open the PDF. Check the password, or enter details manually.")
    if pages > 60:
        raise HTTPException(422, "Over 60 pages. Nothing was imported; enter details manually.")
    if not text.strip():
        raise HTTPException(422, "No text found. Scanned PDFs are not supported; enter details manually.")
    try:
        return extract(text)
    except ValueError:
        raise HTTPException(422, "Layout not recognised. Enter details manually.")

class Proof(Base):
    __tablename__ = "proofs"
    user_id = Column(Integer, primary_key=True)
    key = Column(String, primary_key=True)
    report_id = Column(Integer)
    report_date = Column(String)
    baseline = Column(Integer)
    target = Column(Integer)

class Dispute(Base):
    __tablename__ = "disputes"
    user_id = Column(Integer, primary_key=True)
    account = Column(String, primary_key=True)
    data = Column(JSON, nullable=False)

def proofs(s, uid, latest):
    out = []
    for p in s.scalars(select(Proof).where(Proof.user_id == uid)):
        kind, _, name = p.key.partition(":")
        a = next((x for x in latest.data["accounts"] if x["name"] == name), None)
        seen = a and a["balance" if kind == "util" else "overdue"]
        if latest.id == p.report_id or latest.report_date <= p.report_date:
            result, seen = "Awaiting a newer report", None
        elif seen is None:
            result = "Cannot verify"
        else:
            result = "Target met" if seen <= p.target else "Improved" if seen < p.baseline else "Not improved"
        out.append({"key": p.key, "baseline": p.baseline, "target": p.target, "observed": seen, "result": result})
    return out

def disputed_baseline(rows, account):
    for r in reversed(rows):
        if any(a["name"] == account and a["disputed"] for a in r.data["accounts"]):
            return {"id": r.id, "date": r.report_date}

class DisputeIn(BaseModel):
    account: str = Field(max_length=60)
    status: Literal["draft", "filed", "resolved", "lender_resolved", "rejected"]
    field: Literal["balance", "overdue", "limit", "status"] | None = None
    expected: str = Field(default="", max_length=20)
    filed_on: date | None = None
    reference: str = Field(default="", max_length=60)
    evidence: str = Field(default="", max_length=1000)
    problem: str = Field(default="", max_length=1000)

@app.get("/api/disputes")
def disputes(uid: int = Depends(user_id), s: Session = Depends(db)):
    rows = s.scalars(select(Dispute).where(Dispute.user_id == uid))
    past = history(s, uid)
    return [{"account": r.account, **r.data, "verification": verification.check(r.account, r.data, past), "days_open": (date.today() - date.fromisoformat(r.data["filed_on"])).days
             if r.data["status"] == "filed" else None} for r in rows]

@app.put("/api/disputes")
def put_dispute(body: DisputeIn, uid: int = Depends(user_id), s: Session = Depends(db)):
    rows = history(s, uid)
    row = s.get(Dispute, (uid, body.account))
    if not row and not any(a["name"] == body.account and a["disputed"] for r in rows for a in r.data["accounts"]):
        raise HTTPException(422, "Only entries you confirmed as wrong can be disputed.")
    if body.status == "filed" and not body.filed_on:
        raise HTTPException(422, "Add the filing date.")
    if body.filed_on and body.filed_on > date.today():
        raise HTTPException(422, "Filing date cannot be in the future.")
    expected = body.expected.strip().lower()
    if body.field and expected not in ("", "active", "overdue", "closed") and not expected.isdigit():
        raise HTTPException(422, "Expected value must be a whole number, or active, overdue or closed.")
    base = (row.data.get("baseline") if row else None) or disputed_baseline(rows, body.account)
    events = (row.data.get("events", []) if row else []) + [f"{date.today()}: {body.status}"]
    s.merge(Dispute(user_id=uid, account=body.account, data={**body.model_dump(mode="json", exclude={"account"}), "events": events, "baseline": base}))
    s.commit()
    return {}

@app.get("/api/disputes/letter")
def letter(account: str, uid: int = Depends(user_id), s: Session = Depends(db)):
    row = s.get(Dispute, (uid, account))
    if not row or not row.data.get("problem"):
        raise HTTPException(422, "Save the dispute with a description of the error first.")
    v = row.data
    return {"text": f"Date: {date.today()}\nTo: Grievance Officer\nSubject: Correction of credit information for {account}\n\n"
            f"I request correction of this entry in my credit report.\nError: {v['problem']}\n"
            f"Evidence enclosed: {v['evidence'] or '[list documents]'}\nReference: {v['reference'] or 'not yet issued'}\n\n"
            "Please investigate, correct the record with the credit bureaus and confirm in writing.\n\nName:\nContact:\nSignature:"}

@app.get("/api/history")
def report_history(uid: int = Depends(user_id), s: Session = Depends(db)):
    return [{"id": r.id, "date": r.report_date, "source": r.data.get("source"),
             "overall": domain.utilisation(r.data)["overall"], "score": r.data.get("credit_score"),
             "overdue": sum(a["overdue"] or 0 for a in r.data["accounts"])} for r in history(s, uid)]

@app.delete("/api/reports/{rid}")
def delete_report(rid: int, uid: int = Depends(user_id), s: Session = Depends(db)):
    row = s.get(Report, rid)
    if not row or row.user_id != uid:
        raise HTTPException(404, "Report not found.")
    s.query(Proof).filter(Proof.user_id == uid, Proof.report_id == rid).delete()
    s.delete(row)
    s.commit()
    return {}

class Question(BaseModel):
    question: str = Field(min_length=2, max_length=500)

@app.post("/api/assistant")
def ask(body: Question, uid: int = Depends(user_id), s: Session = Depends(db)):
    rows = history(s, uid)
    found = [{"account": r.account, **r.data} for r in s.scalars(select(Dispute).where(Dispute.user_id == uid))]
    recent = [r.data for r in rows[-2:]]
    if recent:
        recent[-1] = profile(s, uid)  # include payments recorded since the report
    estimate = current(s, uid)
    return assistant.answer(body.question, recent, found, estimate and estimate["anchor"])

class Evidence(Base):
    __tablename__ = "evidence"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    account = Column(String, nullable=False)
    filename = Column(String, nullable=False)
    mime = Column(String, nullable=False)
    content = Column(LargeBinary, nullable=False)

MAGIC = {b"%PDF": "application/pdf", b"\x89PNG": "image/png", b"\xff\xd8\xff": "image/jpeg"}

def own_evidence(s, uid, eid):
    row = s.get(Evidence, eid)
    if not row or row.user_id != uid:
        raise HTTPException(404, "File not found.")
    return row

@app.post("/api/evidence")
def add_evidence(file: UploadFile, account: str = Form(...), uid: int = Depends(user_id), s: Session = Depends(db)):
    if not s.get(Dispute, (uid, account)):
        raise HTTPException(422, "Save the dispute first.")
    raw = file.file.read(5_000_001)
    mime = next((t for sig, t in MAGIC.items() if raw.startswith(sig)), None)
    if not mime or len(raw) > 5_000_000:
        raise HTTPException(422, "Attach a PDF, PNG or JPG up to 5 MB.")
    if len(list_evidence(account, uid, s)) >= 10:
        raise HTTPException(422, "A dispute can hold up to 10 files.")
    name = re.sub(r"[^\w. -]", "_", os.path.basename(file.filename or "file"))[-80:]
    s.add(Evidence(user_id=uid, account=account, filename=name, mime=mime, content=raw))
    s.commit()
    return {}

@app.get("/api/evidence")
def list_evidence(account: str, uid: int = Depends(user_id), s: Session = Depends(db)):
    rows = s.execute(select(Evidence.id, Evidence.filename).where(Evidence.user_id == uid, Evidence.account == account))
    return [{"id": i, "filename": n} for i, n in rows]

@app.get("/api/evidence/{eid}")
def get_evidence(eid: int, uid: int = Depends(user_id), s: Session = Depends(db)):
    row = own_evidence(s, uid, eid)
    return Response(row.content, media_type=row.mime, headers={"X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'attachment; filename="{row.filename.encode("ascii", "replace").decode()}"'})

@app.delete("/api/evidence/{eid}")
def remove_evidence(eid: int, uid: int = Depends(user_id), s: Session = Depends(db)):
    s.delete(own_evidence(s, uid, eid))
    s.commit()
    return {}

@app.get("/api/diagnostics")
def diagnostics(uid: int = Depends(user_id)):
    return assistant.probe()

profile, scenario, on_score, on_payment, current, ledger, comparisons = scoring.register(app, Base, db, user_id, history, Dispute)
due_actions = features.register(app, Base, db, user_id, history, Dispute, on_score, on_payment)
journey.register(app, db, user_id, history, Dispute, Done, proofs, profile, current, ledger, comparisons, parse_lines)
Base.metadata.create_all(engine)
if (HERE / "static").is_dir():
    app.mount("/", StaticFiles(directory=HERE / "static", html=True))
