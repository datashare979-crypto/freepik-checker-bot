"""Konfigurasi runtime bot."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    bot_token: str
    allowed_user_ids: frozenset[int]
    http_timeout: float
    log_level: str

    @property
    def is_public(self) -> bool:
        return not self.allowed_user_ids


def _parse_user_ids(raw: str | None) -> frozenset[int]:
    if not raw:
        return frozenset()
    ids: set[int] = set()
    for chunk in raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            ids.add(int(chunk))
        except ValueError:
            logging.getLogger(__name__).warning("Mengabaikan ALLOWED_USER_IDS yang tidak valid: %r", chunk)
    return frozenset(ids)


def load_settings() -> Settings:
    bot_token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not bot_token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN belum di-set. Salin .env.example -> .env dan isi token dari @BotFather."
        )
    return Settings(
        bot_token=bot_token,
        allowed_user_ids=_parse_user_ids(os.environ.get("ALLOWED_USER_IDS")),
        http_timeout=float(os.environ.get("HTTP_TIMEOUT", "15") or "15"),
        log_level=(os.environ.get("LOG_LEVEL") or "INFO").upper(),
    )
