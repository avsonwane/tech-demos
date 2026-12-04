"""Redact credential values before any note leaves the process."""

from __future__ import annotations

SECRET_KEYS = (
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "FYERS_APP_ID",
    "FYERS_ACCESS_TOKEN",
    "KITE_API_KEY",
    "KITE_ACCESS_TOKEN",
    "BREEZE_API_KEY",
    "BREEZE_API_SECRET",
    "BREEZE_SESSION_TOKEN",
    "BREEZE_USER_ID",
)


def env_get(env: dict, key: str) -> str:
    value = env.get(key)
    if value is None:
        return ""
    return str(value).strip()


def redact(text: str, env: dict) -> str:
    cleaned = text
    for key in SECRET_KEYS:
        secret = env_get(env, key)
        if len(secret) >= 4 and secret in cleaned:
            cleaned = cleaned.replace(secret, "[redacted]")
    return cleaned
