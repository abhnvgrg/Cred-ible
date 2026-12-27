# cred-ible 🇮🇳

> **Unlock trust for India's credit-invisible borrowers.**

cred-ible is an AI-powered alternative credit scoring engine that translates UPI transaction behaviour, bill repayment discipline, and GST compliance into a fast, explainable lending decision. Built for freelancers, gig workers, street merchants, and micro-entrepreneurs who have real financial activity but no formal credit trail.

**Live Demo:** [cred-ible.vercel.app](https://cred-ible.vercel.app)

---

## The Problem

Over 400 million working Indians are effectively **credit-invisible** — not because they're risky, but because conventional bureau scores (CIBIL, Experian) only see EMI repayments and credit card history. A street vendor who pays rent on time every month, runs ₹80,000/month through UPI, and files GST diligently still shows up as *No Score*.

cred-ible fixes that.

---

## How It Works

```
Applicant Data (UPI + Bureau + Alternate)
         │
         ▼
┌─────────────────────────┐
│   cred-ible Engine      │  ← Four scoring agents blended 50/50 with a model
│   (FastAPI Backend)     │    trained on 10,795 synthetic New-to-Credit borrowers
└─────────┬───────────────┘
          │  Logic Score (300–900)
          ▼
┌─────────────────────────┐
│   Loan Marketplace      │  ← Sample lender offers filtered by score band
│   + What-If Simulator   │  ← "What if I reduce my credit utilisation?"
└─────────────────────────┘
```

---

##  Key Features

| Feature | Description |
|---|---|
| **Logic Score Engine** | Generates a 300–900 score using UPI activity, GST compliance, utility & mobile bill history — not just bureau data |
| **Statement Parser** | Reads PDF and CSV statements from SBI, HDFC, ICICI and Axis, with a generic fallback, and audits them for gaps and inconsistent balances |
| **AI Processing Agents** | Live agent pipeline: Income Agent → Repayment Agent → Lifestyle Agent → Compliance Agent |
| **What-If Simulator** | Predicts score impact of behavioural changes (e.g. reducing credit utilisation, paying bills on time) |
| **Loan Marketplace** | Shows illustrative offers from three sample lenders, filtered and sized by score band. No real lender is connected |
| **NTC Borrower Support** | New-to-Credit applicants scored entirely on alternate data. Bureau data is never requested |
| **Offline Fallback** | If the backend is unreachable, the browser applies the same agent rules without the trained model and labels the result as an estimate |
| **Compliance Checks** | Flags prohibited attributes such as gender, caste or religion. Scores are decision support for use alongside lender underwriting |

---

##  Pages

| Route | Purpose |
|---|---|
| `/intake` | Statement upload and basic borrower details |
| `/persona-selection` | Walkthrough with synthetic borrowers |
| `/credit-dashboard` | Explained assessment result |
| `/what-if` | Behaviour-change simulation |
| `/marketplace` | Illustrative product matches |
| `/methodology` | Inputs, exclusions and limitations of the score |

---

##  Technology Stack

### Frontend
- **Framework:** [Next.js 14](https://nextjs.org/) — App Router, Server Components
- **UI Library:** [React 18](https://react.dev/)
- **Styling:** [TailwindCSS](https://tailwindcss.com/)
- **Language:** TypeScript

### Backend
- **Framework:** [FastAPI](https://fastapi.tiangolo.com/)
- **Language:** Python 3.10+
- **ML Runtime:** scikit-learn (gradient boosting for the Logic Score, random forest for risk category)
- **Server:** Uvicorn

### Data & ML
- Synthetic training data (see [Datasets](#datasets)); the trained models are committed in `backend/artifacts/`
- Model targets: **credit score** (regression, 300–900) and **risk category** (low / medium / high)

---

##  Repository Structure

```
cred-ible/
├── backend/                        # FastAPI backend service
│   ├── app/
│   │   ├── main.py                 # Entry point: score, auth, marketplace, model routes
│   │   ├── routes/                 # Statement parsing and signal simulation routes
│   │   ├── agents.py               # Income, repayment, lifestyle and compliance agents
│   │   ├── score_model.py          # Trained Logic Score model
│   │   ├── resolver.py             # Blends agents and model into the final score
│   │   ├── score_bands.py          # Score scale, risk levels and loan bands
│   │   ├── ml_model.py             # Risk-category model and training entry point
│   │   ├── experience.py           # What-if simulator and marketplace offers
│   │   ├── parsers/                # Bank statement parsing, signals, evidence, audit
│   │   └── schemas/                # Pydantic request/response schemas
│   ├── artifacts/                  # Trained models and their holdout metrics
│   ├── tests/                      # Pytest suite
│   ├── train_model.py              # Model training script
│   └── requirements.txt            # Python dependencies
│
├── frontend/                       # Next.js web application
│   ├── app/                        # App Router pages and layouts
│   ├── components/                 # Reusable UI components
│   ├── lib/                        # API client, types and offline scoring
│   └── tests/                      # Vitest suite
│
├── generate_test_statements.py     # Creates synthetic bank statements for testing
├── package.json
└── README.md
```

---

##  Getting Started

### Prerequisites

- Node.js v18+
- Python 3.10+
- npm or yarn

---

### 1. Clone the Repository

```bash
git clone https://github.com/abhnvgrg/Cred-ible.git
cd Cred-ible
```

---

### 2. Backend Setup

```bash
cd backend

# Create and activate a virtual environment
python -m venv .venv

# Windows
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment config
cp .env.example .env

# Start the API server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --env-file .env
```

The backend will be live at `http://127.0.0.1:8000`.  
Check the health endpoint: `http://127.0.0.1:8000/health`  
Interactive API docs: `http://127.0.0.1:8000/docs`

---

### 3. Frontend Setup

Open a new terminal from the repo root:

```bash
cd frontend

# Install dependencies
npm install

# Copy environment config
cp .env.example .env.local
# (The default config points to http://127.0.0.1:8000)

# Start the dev server
npm run dev
```

The frontend will be live at `http://localhost:3000`.

---

##  Tests

```bash
# Frontend, from the repo root
npm test

# Backend
cd backend
pip install -r requirements-dev.txt
pytest
```

Set `TEST_DATABASE_URL` to run the backend tests against Postgres instead of SQLite. Use an empty one,
because the tests create accounts in it. GitHub Actions runs both suites on pull requests to `main`.

---

##  Model Training

The repository ships with trained models, so training is optional. The training CSV is not kept in the
working tree. Restore it from git history, then train:

```bash
# From the repo root
git restore --source 2de7188 -- 50kborr.csv

cd backend
python train_model.py --dataset ../50kborr.csv
```

This trains two models:

| Model | Target | Used for | Holdout result |
|---|---|---|---|
| Logic Score model | `credit_score` (300–900) | Half of every live score | R² 0.84, mean error about 16 points |
| Risk model | Low / Medium / High | `/model/predict-risk` only | 90% accuracy, macro F1 0.84 |

These figures describe fit to **synthetic** data. They are not evidence of accuracy on real borrowers.

### Logic Score inputs

The Logic Score model trains on the New-to-Credit borrowers only and uses signals the app can observe:

| Category | Inputs |
|---|---|
| **Income and balances** | monthly income, 3-month average balance, savings rate |
| **UPI activity** | monthly transaction count and value |
| **Payment discipline** | mobile, utility and rent payment timeliness, GST filing consistency |
| **Debt** | EMI to income ratio |

Identifiers, gender, marital status and columns that reveal the lending outcome are excluded from both
models. The dataset's 4-class `loan_decision` is not predicted: it judges loan requests averaging about
₹38 lakh, far above the limits this app recommends.

---

## 🔌 API Reference

Base URL: `http://127.0.0.1:8000`

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service health check |
| `POST` | `/parse/statement` | Upload a PDF or CSV statement, receive signals ready for `/score` |
| `POST` | `/score` | Submit applicant signals, receive Logic Score, risk level and loan range |
| `POST` | `/score/demo/{persona_id}` | Score a demo persona: `raju`, `priya` or `mohammed` |
| `POST` | `/simulate/what-if` | What-if simulation used by the app |
| `POST` | `/score/simulate` | Estimate the score change between two sets of signals |
| `GET` | `/marketplace/offers` | Fetch sample lender offers for a given score |
| `POST` | `/auth/register` | Create an account. Always issued the `analyst` role |
| `POST` | `/auth/login` | Exchange credentials for a signed access token |
| `POST` | `/auth/password-reset/request` | Email a one-time password reset link |
| `POST` | `/auth/password-reset/confirm` | Set a new password with a reset token |
| `POST` | `/model/predict-risk` | Predict a low / medium / high risk category |
| `GET` | `/model/datasets` | List datasets `/model/train` accepts — **admin only** |
| `POST` | `/model/train` | Trigger model retraining — **admin only** |

### Authentication

Accounts are stored in Postgres, or a local SQLite file in development, with bcrypt-hashed passwords. `/auth/login`
returns a session token valid for 8 hours; send it as `Authorization: Bearer <token>`.

Two roles: `analyst` (default) and `admin`. Registration never grants `admin`
— promote a user deliberately, or create one directly:

```python
from app.auth import create_user
create_user(email="you@example.com", password="a-long-password",
            full_name="You", organization="Acme", role="admin")
```

Retraining overwrites the model artifact that every scoring request reads, so
`/model/train` is admin-gated and takes a **dataset name** from
`/model/datasets` — never a filesystem path.

Sessions are server-side: the bearer token is an opaque random string and the
database stores only its SHA-256 fingerprint, so a leaked database file hands
over no live sessions. Logout, password reset, and role changes therefore take
effect immediately rather than waiting for a token to expire. 
`/auth/login` is throttled per account.

**Deploying:** set `DATABASE_URL` to a Postgres database. Without it accounts go to a local SQLite file,
which hosts such as Render's free plan delete on every restart. The tables are created on startup.
Accounts in an existing SQLite file are not copied across.

**Password reset** emails a one-time link that expires after 60 minutes. The API never returns or logs
the token. It needs these settings, and answers `503` until they are all present:

```text
CREDIBLE_SMTP_HOST=smtp.example.com
CREDIBLE_SMTP_PORT=587
CREDIBLE_SMTP_STARTTLS=true
CREDIBLE_SMTP_USERNAME=...
CREDIBLE_SMTP_PASSWORD=...
CREDIBLE_SMTP_FROM=no-reply@example.com
CREDIBLE_PASSWORD_RESET_URL=https://your-app.example/reset-password
```

Full interactive docs at `/docs` (Swagger UI) or `/redoc`.

---

##  AI Agent Pipeline

When an applicant is scored, four agents run in parallel:

```
1. Income Agent        → UPI consistency, income stability, tenure and income proof
2. Repayment Agent     → Rent, utility and EMI payment discipline
3. Lifestyle Agent     → Mobile recharge regularity, app usage and spending diversity
4. Compliance Agent    → Prohibited attributes, GST irregularity and fraud indicators
```

The agents use fixed rules by default and can use an LLM when one is configured (see
[backend/README.md](backend/README.md)).

**How the final score is built**

1. Income (40%), repayment (40%) and lifestyle (20%) are combined into an agent score out of 100.
2. That is averaged 50/50 with the trained Logic Score model.
3. The compliance penalty is subtracted, and the result is scaled to 300–900.

If the model file is missing, scoring continues on the agents alone.

**Signals that a statement does not show**

Rent, GST, EMI and utility behaviour are measured from matching payments in the statement. A payment
counts as late when it lands more than 5 days after its usual date, because statements do not show due
dates. Missed GST filings are inferred from missing GST payments, so a nil return looks like a missed one.
Anything not visible, such as cash rent or app usage, is scored neutrally and listed as a parser warning.

---

## Datasets

The datasets were removed from the working tree to keep it small. All are synthetic and can be restored
with `git restore --source <commit> -- <file>`.

| File | Commit | Rows | Description |
|---|---|---|---|
| `50kborr.csv` | `2de7188` | 50,000 | Primary training dataset: 50 columns, 10,795 New-to-Credit borrowers |
| `1000bor.csv` | `19c6fbc` | 1,000 | Earlier training dataset, risk model only |
| `credit_score_demo_100b_5yr.xlsx` | `90ccfb5` | 100 | Business credit workbook covering 5 years, risk model only |

---

##  Disclaimer & RBI Compliance

cred-ible outputs are **decision-support insights** and must be combined with full lender underwriting under prevailing [RBI digital lending guidelines](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=54178).

- Demo and assessment inputs may be retained for up to 30 days for audit, grievance resolution, and model monitoring purposes.
- This platform does not constitute a credit bureau or a regulated NBFC/bank.
- All training data used in this repository is **synthetic** and does not contain real personal financial information.

---

##  Contributing

Pull requests are welcome. For major changes, please open an issue first to discuss what you'd like to change.

1. Fork the repo
2. Create your feature branch (`git checkout -b feature/your-feature`)
3. Commit your changes (`git commit -m 'Add some feature'`)
4. Push to the branch (`git push origin feature/your-feature`)
5. Open a Pull Request


---

<div align="center">
   <a href="https://cred-ible.vercel.app">cred-ible.vercel.app</a>
</div>
