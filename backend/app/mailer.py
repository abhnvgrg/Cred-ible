"""Transactional email delivery for account recovery.

SMTP credentials are supplied by the deployment environment; reset tokens are never
returned by the API or written to application logs.
"""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode

from .storage import PASSWORD_RESET_TTL_SECONDS

REQUIRED_SETTINGS = (
    "CREDIBLE_SMTP_HOST",
    "CREDIBLE_SMTP_USERNAME",
    "CREDIBLE_SMTP_PASSWORD",
    "CREDIBLE_SMTP_FROM",
    "CREDIBLE_PASSWORD_RESET_URL",
)


class EmailError(RuntimeError):
    """Base class for recovery email failures."""


class EmailConfigurationError(EmailError):
    """Raised when recovery email has not been configured for this deployment."""


class EmailDeliveryError(EmailError):
    """Raised when a configured SMTP server cannot accept a recovery email."""


def is_configured() -> bool:
    return all(os.getenv(name, "").strip() for name in REQUIRED_SETTINGS)


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise EmailConfigurationError(f"{name} is not configured")
    return value


def send_password_reset_email(recipient: str, token: str) -> None:
    host = _required("CREDIBLE_SMTP_HOST")
    username = _required("CREDIBLE_SMTP_USERNAME")
    password = _required("CREDIBLE_SMTP_PASSWORD")
    sender = _required("CREDIBLE_SMTP_FROM")
    reset_url = _required("CREDIBLE_PASSWORD_RESET_URL")
    port = int(os.getenv("CREDIBLE_SMTP_PORT", "587"))
    use_starttls = os.getenv("CREDIBLE_SMTP_STARTTLS", "true").lower() not in {"0", "false", "no"}
    separator = "&" if "?" in reset_url else "?"
    link = f"{reset_url}{separator}{urlencode({'token': token})}"

    message = EmailMessage()
    message["Subject"] = "Reset your Cred-ible password"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        "We received a request to reset your Cred-ible password.\n\n"
        f"Reset it here: {link}\n\n"
        f"This link expires in {PASSWORD_RESET_TTL_SECONDS // 60} minutes and can be used once. "
        "If you did not request it, you can ignore this email."
    )

    try:
        with smtplib.SMTP(host, port, timeout=12) as client:
            if use_starttls:
                client.starttls()
            client.login(username, password)
            client.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError("Password-reset email could not be delivered") from exc
