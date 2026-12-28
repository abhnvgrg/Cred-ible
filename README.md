# cred-ible 🇮🇳

> **Unlock trust for India's credit-invisible borrowers.**

cred-ible reads six months of a bank statement and turns it into a credit score with reasons, for people who have
real financial activity but no credit history: freelancers, gig workers, street vendors and small shops.

The score was learned from **681 real loans**. It is five numbers anyone can check by hand, and it ranks borrowers as
well as a black box does (AUC 0.88, against 0.54 for income alone). See the [model card](backend/training/README.md).

**Live Demo:** [cred-ible.vercel.app](https://cred-ible.vercel.app)

---

## The Problem

Credit scores are built from past loans, so someone who never had one has no score. By March 2026,
[74% of India's 89 crore adults aged 18 to 60](https://newsroom.transunioncibil.com/credit-growth-in-uttar-pradesh-madhya-pradesh-bihar-outpaced-that-of-traditional-strongholds/)
had ever taken a retail loan. That leaves about 23 crore who have not. A street vendor who pays rent on time every
month still shows up as *no score*.

---

## How It Works

```
Bank statement (PDF or CSV from SBI, HDFC, ICICI, Axis, or a generic format)
      │  parsers/            every transaction, checked for gaps and edited balances
      ▼
cash_flow.py                 five habits, measured the same way as in training
      │
      ▼
scorecard.json               300 + up to 600 points
      │
      ├─ reasons.py          why, with the dates and amounts from the statement
      ├─ affordability.py    how large a loan fits
      └─ resolver.py         what a person should check
```

| Habit | Points |
|---|---|
| Never runs out of money (no bounced payment or low-balance charge) | 170 |
| Days with at least half a month's income in the account | 140 |
| Lowest balance | 110 |
| Steady income | 100 |
| Regular payments such as rent and bills | 80 |

| Score | Missed payments, on loans the model had not seen |
|---|---|
| 800 to 900 | 2 of 269 |
| 650 to 799 | 26 of 299 |
| 300 to 649 | 47 of 113 |

The loans come from a Czech bank in the 1990s, the only public data I found with both statements and outcomes. The
ranking is tested, but the exact rates are not known for India. The [model card](backend/training/README.md) has every
test, the fairness check and the limits.

---

##  Key Features

| Feature | Description |
|---|---|
| **Score** | 300 to 900 from five habits, learned from real loans. The points shown always add up to the score |
| **Statement Parser** | Reads PDF and CSV statements from SBI, HDFC, ICICI and Axis, with a generic fallback, and audits them for gaps and inconsistent balances |
| **Reasons** | Each habit is explained with the dates and amounts from the statement, and what would add points |
| **What-If Simulator** | Uses the same scorecard, so it cannot disagree with the score |
| **Loan Marketplace** | Shows illustrative offers from three sample lenders, filtered and sized by score band. No real lender is connected |
| **Loan limit** | A monthly payment of at most a fifth of income, less for lower scores, and never past the RBI cap for low-income households |
| **Offline Fallback** | If the backend is unreachable, the browser shows a rough estimate from older rules and labels it as one |
| **Checks for a person** | Edited balances, short statements and prohibited attributes such as caste or religion are flagged. Flags never change the score |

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
- **Model:** a scorecard in a JSON file, so the running app needs no ML library
- **Server:** Uvicorn

### Data & ML
- 681 real loans with 75 missed ([PKDD'99](https://sorry.vse.cz/~berka/challenge/pkdd1999/berka.htm)), measured signals in `backend/training/loans.csv`
- Trained with NumPy and SciPy, compared with scikit-learn's boosted trees

---

##  Repository Structure

```
cred-ible/
├── backend/                        # FastAPI backend service
│   ├── app/
│   │   ├── main.py                 # Entry point: score, auth and marketplace routes
│   │   ├── statements.py           # From a statement file to everything known about the borrower
│   │   ├── parsers/                # Bank formats, signals, payment evidence, audit
│   │   ├── cash_flow.py            # The five habits, for training and live scoring alike
│   │   ├── scorecard.py / .json    # The model
│   │   ├── reasons.py              # Points turned into sentences
│   │   ├── affordability.py        # Loan limit
│   │   ├── resolver.py             # Builds the full assessment
│   │   ├── explanation.py          # Optional LLM rewording, checked against the facts
│   │   └── experience.py           # What-if simulator and marketplace offers
│   ├── training/                   # Loans, training, evaluation and the model card
│   ├── tests/                      # Pytest suite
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

```bash
cd backend
pip install -r requirements-dev.txt
python -m training.train       # writes app/scorecard.json
python -m training.evaluate    # writes training/report.json
```

Training takes under a second and gives the same scorecard every time. A test trains again and fails if the shipped
one differs. Everything else is in the [model card](backend/training/README.md).

---

## 🔌 API Reference

Base URL: `http://127.0.0.1:8000`

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service health check |
| `POST` | `/parse/statement` | Upload a PDF or CSV statement, receive what it shows, ready for `/score` |
| `POST` | `/score` | Score a parsed statement: points and reasons per habit, risk level and loan limit |
| `POST` | `/score/demo/{persona_id}` | Score a demo persona: `raju`, `priya` or `mohammed` |
| `POST` | `/simulate/what-if` | What-if simulation used by the app |
| `GET` | `/model/card` | The whole model as JSON |
| `GET` | `/marketplace/offers` | Fetch sample lender offers for a given score |
| `POST` | `/auth/register` | Create an account. Always issued the `analyst` role |
| `POST` | `/auth/login` | Exchange credentials for a signed access token |
| `POST` | `/auth/password-reset/request` | Email a one-time password reset link |
| `POST` | `/auth/password-reset/confirm` | Set a new password with a reset token |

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

##  Where AI is used, and where it is not

The score is arithmetic. An LLM can be switched on to reword the explanation in simpler English
([backend/README.md](backend/README.md)). It never sees the statement, and its text is thrown away if a number differs
from the facts or if it promises anything. If the call fails, the original explanation stays and the score is the same.

**Seen but not scored.** Rent, instalment and GST payments are measured and shown to the lender. They earn no points,
because no public data says whether their timing predicts repayment.

---

##  Disclaimer & RBI Compliance

cred-ible outputs are **decision-support insights** and must be combined with full lender underwriting under prevailing [RBI digital lending guidelines](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=54178).

- Demo and assessment inputs may be retained for up to 30 days for audit, grievance resolution, and model monitoring purposes.
- This platform does not constitute a credit bureau or a regulated NBFC/bank.
- The training data is a public research dataset with no names. The demo borrowers are invented.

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
