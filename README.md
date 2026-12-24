# CredPilot

Turns a credit report into one clear next step: what to do, what it costs, what it could gain, and whether it worked.
All borrower data is synthetic. Every figure is calculated; none is typed into the screens.

## Run it (two terminals; Python 3.10+, Node 18+)

    cd backend
    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    uvicorn main:app --reload

    cd frontend
    npm install                      # run this again: font packages changed
    npm run dev

Open http://localhost:5173. For the assistant with Gemini, copy `backend/.env.example` to `backend/.env` and add your key.
Never commit or submit `.env`.

## Demo (3 minutes)
1. **Explore with a synthetic borrower** (score 642, one overdue card, two highly used cards, one loan).
2. The home screen is the climb: score = altitude, moves = camps. Start the next step and record the ₹4,500 overdue payment. The climber moves up.
3. Tap the *Pay down* camp and drag the slider. Nothing is saved.
4. **How is this calculated?** shows the whole model.
5. **Debt-free date** button: move the monthly amount.
6. **My report** → *Use next month's synthetic report* → **Save as new report** → **Proof** shows what really changed.

The buttons under the next-step card hold the rest: All steps, My money, Debt-free date, Problems.

## How it fits together
| File | Job |
|---|---|
| `backend/domain.py` | Utilisation, dues, safe budget, issue rules, report comparison |
| `backend/predictor.py` | Score model: factor budgets, usage curve, ranges |
| `backend/planner.py` | Ordered moves, best card payment per rupee, payoff timelines |
| `backend/journey.py` | `/api/journey` (stage, next step, moves), `/api/payoff`, `/api/model` |
| `backend/main.py`, `features.py`, `scoring.py` | Login, reports, disputes, reminders, payments, predictions |
| `frontend/src/Mountain.jsx`, `Climb.jsx`, `Payoff.jsx` | Home: the mountain, next step, side panels, planner |
| `frontend/src/Panels.jsx` | Move preview, dispute, reminder, explanation panels |

## Calculations
- Usage = balance ÷ limit. Safe extra budget = cash − essentials − buffer − dues, never below 0.
- Score estimate = your actual score + the modelled change. Weights follow FICO's published factors (payment history 35%,
  amounts owed 30%, new credit 10%). The curve, caps, 40% low end and near-900 scaling are **project assumptions**.
- Moves: overdue first, then dues, then whichever card payment gives the most points per rupee. Each is measured on top of
  the ones before.
- Payoff: each month add balance × rate ÷ 12, pay minimums, put the rest on one target (highest rate or smallest balance).
  Minimum dues are held at the report's values.
- Proof compares saved reports only. A recorded payment or "resolved" dispute is not proof.

## Tests
    cd backend && pytest -q

## Limits
Not the CIBIL formula and not validated against real outcomes. Age and mix of credit are not modelled. Real-report PDF
extraction is experimental. Payments are recorded, not executed. Reminders are in-app only.

## Likely interview questions
- **Where do the points come from?** `predictor.py`; the in-app explanation and slide 7 work one through by hand.
- **Is it accurate?** Not yet known. Each actual score is stored beside the earlier estimate so it can be calibrated.
- **Why ranges?** The formula is not public and reports update with a delay.
- **Why not let the AI calculate?** Money figures must be repeatable and testable; Gemini only chooses functions and explains.
- **Why snapshots?** History stays intact, so two dates can be compared.
