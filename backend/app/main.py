from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import database, explanation, mailer, storage
from .auth import (
    AuthError,
    authenticate,
    get_current_user,
    check_login_allowed,
    clear_login_failures,
    create_session,
    create_user,
    end_session,
    init_db,
    record_login_failure,
)
from .experience import get_marketplace_offers, run_what_if_simulation
from .fixtures import DEMO_BORROWERS, load_personas
from .resolver import NotScorable, assess
from .routes.parse import router as parse_router
from .schemas import (
    AuthResponse,
    BorrowerSignalInput,
    LoginRequest,
    MarketplaceResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    ScoreResponse,
    WhatIfRequest,
    WhatIfResponse,
)
from .scorecard import SCORECARD_PATH

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield
    database.close_pool()


def _seconds_until_expiry(expires_at_utc: str) -> int:
    expires_at = datetime.fromisoformat(expires_at_utc)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    remaining = int((expires_at - datetime.now(timezone.utc)).total_seconds())
    return max(1, remaining)


app = FastAPI(
    title="Cred-ible Scoring API",
    version="1.0.0",
    description="Credit scores from bank statements, learned from real loans, for people with no credit history.",
    lifespan=lifespan,
)

DEFAULT_ALLOWED_ORIGINS = [
    "https://cred-ible.vercel.app",
    "https://www.cred-ible.vercel.app",
    "http://localhost:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
]


def _allowed_origins() -> list[str]:
    configured = os.getenv("CREDIBLE_ALLOWED_ORIGINS", "")
    if configured.strip():
        return [origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip()]

    return DEFAULT_ALLOWED_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_origin_regex=r"https://cred-ible(?:-[a-z0-9-]+)?\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(parse_router)


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "service": "Cred-ible Scoring API",
        "status": "ok",
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/orchestration/status")
async def orchestration_status() -> dict[str, str]:
    return explanation.status()


@app.get("/personas")
async def list_personas() -> dict[str, list[dict[str, str]]]:
    return {
        "personas": [
            {"id": demo.id, "name": demo.request.borrower_name, "profile": demo.profile} for demo in DEMO_BORROWERS
        ]
    }


@app.post("/score", response_model=ScoreResponse)
async def score_borrower(
    payload: BorrowerSignalInput,
    _: dict = Depends(get_current_user),
) -> ScoreResponse:
    try:
        result = assess(payload)
    except NotScorable as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result.explanation = await explanation.reword(result.explanation)
    return result


@app.post("/score/demo/{persona_id}", response_model=ScoreResponse)
async def score_demo_persona(persona_id: str) -> ScoreResponse:
    persona = load_personas().get(persona_id.lower())
    if not persona:
        raise HTTPException(status_code=404, detail=f"Unknown demo persona '{persona_id}'")
    return await score_borrower(persona)


def _auth_response(user: dict, message: str, token: str, ttl: int) -> AuthResponse:
    return AuthResponse(
        user_id=user["user_id"],
        full_name=user["full_name"],
        work_email=user["work_email"],
        organization=user["organization"],
        role=user["role"],
        session_token=token,
        expires_in_seconds=ttl,
        message=message,
    )


@app.post("/auth/login", response_model=AuthResponse)
async def login(payload: LoginRequest) -> AuthResponse:
    key = payload.email.strip().lower()
    check_login_allowed(key)

    user = authenticate(payload.email, payload.password)
    if user is None:
        record_login_failure(key)
        raise HTTPException(status_code=401, detail="Incorrect email or password.")

    clear_login_failures(key)
    token, ttl = create_session(user["user_id"])
    return _auth_response(user, "Signed in successfully.", token, ttl)


@app.post("/auth/register", response_model=AuthResponse, status_code=201)
async def register(payload: RegisterRequest) -> AuthResponse:
    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=400, detail="Password and confirm password must match."
        )
    try:
        user = create_user(
            email=payload.work_email,
            password=payload.password,
            full_name=payload.full_name,
            organization=payload.organization,
        )
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    token, ttl = create_session(user["user_id"])
    return _auth_response(user, "Workspace account created successfully.", token, ttl)


@app.get("/auth/me", response_model=AuthResponse)
async def who_am_i(user: dict = Depends(get_current_user)) -> AuthResponse:
    return _auth_response(
        user,
        "Session active.",
        user["session_token"],
        _seconds_until_expiry(user["expires_at_utc"]),
    )


@app.post("/auth/logout")
async def logout(user: dict = Depends(get_current_user)) -> dict:
    end_session(user["session_token"])
    return {"message": "Signed out."}


def _deliver_password_reset(recipient: str, token: str) -> None:
    try:
        mailer.send_password_reset_email(recipient, token)
    except mailer.EmailError:
        storage.discard_password_reset(token)
        logger.exception("A password reset email could not be delivered.")


@app.post("/auth/password-reset/request")
async def password_reset_request(
    payload: PasswordResetRequest, background_tasks: BackgroundTasks
) -> dict:
    # Checked before the lookup so the answer never depends on whether the account exists.
    if not mailer.is_configured():
        raise HTTPException(status_code=503, detail="Password reset email is not configured.")

    work_email = payload.work_email.strip()
    try:
        token = storage.create_password_reset(work_email)
    except AuthError:
        token = None

    if token is not None:
        background_tasks.add_task(_deliver_password_reset, work_email, token)

    return {
        "message": "If an account exists for that email, a reset link has been sent."
    }


@app.post("/auth/password-reset/confirm")
async def password_reset_confirm(payload: PasswordResetConfirm) -> dict:
    try:
        ok = storage.consume_password_reset(payload.token, payload.new_password)
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(
            status_code=400, detail="That reset link is invalid or has expired."
        )
    return {"message": "Password updated. Please sign in again."}


@app.post("/simulate/what-if", response_model=WhatIfResponse)
async def what_if(
    payload: WhatIfRequest,
    _: dict = Depends(get_current_user),
) -> WhatIfResponse:
    return run_what_if_simulation(payload)


@app.get("/marketplace/offers", response_model=MarketplaceResponse)
async def marketplace_offers(score: int = 670) -> MarketplaceResponse:
    return get_marketplace_offers(score, None)


@app.get("/model/status")
async def model_status() -> dict[str, bool]:
    return {"trained": SCORECARD_PATH.exists()}


@app.get("/model/card")
async def model_card() -> dict:
    """The whole model: five signals, their points, and what they were learned from."""
    return json.loads(SCORECARD_PATH.read_text(encoding="utf-8"))
