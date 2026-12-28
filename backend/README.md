# Cred-ible Backend

A FastAPI service that reads bank statements, scores them and manages accounts.

## Local setup

1. Open a terminal in `backend`
2. Create a virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. Run the API server:
   ```powershell
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

## The model

Five numbers in `app/scorecard.json`. How they were learned and tested: [training/README.md](training/README.md).

## Optional: reworded explanations

An LLM can reword the explanation. It cannot change the score, and its text is used only if every number in it
matches. Any OpenAI-compatible endpoint works:

```powershell
$env:CREDIBLE_LLM_ORCHESTRATION="true"
$env:CREDIBLE_LLM_API_KEY="your_api_key"
$env:CREDIBLE_LLM_MODEL="gpt-4.1-mini"
$env:CREDIBLE_LLM_ENDPOINT="https://api.openai.com/v1/chat/completions"
$env:CREDIBLE_LLM_TIMEOUT_SECONDS="8"
```

`GET /orchestration/status` says whether it is on.

## Statement parser API

The parser ingests PDF/CSV statements and measures what `/score` needs.

- `POST /parse/statement` (multipart):
  - `file` (PDF or CSV)
  - `borrower_name`
  - `employment_type`
  - `gst_applicable`
  - `loan_amount_requested`
- `GET /parse/personas` for the three demo borrowers. Their statements are in `app/fixtures`, written by `python -m scripts.demo_statements`

Synthetic test statements can be generated from repo root with:

```powershell
python generate_test_statements.py
```

## Health check

- `https://cred-ible.onrender.com/health`

## CORS configuration

The API allows the production Vercel app, local development origins, and matching Vercel preview URLs by default.

To override the allowlist in deployment, set:

```powershell
$env:CREDIBLE_ALLOWED_ORIGINS="https://cred-ible.vercel.app,https://your-preview-or-custom-domain.vercel.app"
```
