"""Freepik API key checker.

Mengecek apakah sebuah API key Freepik aktif, dan membaca informasi rate-limit
dari header response (jika tersedia) untuk menghitung persentase pemakaian.

Pendekatan:
- Lakukan satu request ringan ke endpoint stock content (`/v1/resources?limit=1`).
- 200/2xx -> key aktif.
- 401     -> key tidak valid / dinonaktifkan.
- 403     -> key dilarang / tidak punya akses.
- 429     -> aktif tapi sudah melebihi rate limit (limit hari ini habis).
- Lain    -> dianggap unknown / error transient.

Header rate-limit dari Freepik tidak resmi didokumentasikan, jadi kita
mendeteksi semua header yang menyerupai pola `*ratelimit*` / `*quota*`
secara case-insensitive, lalu mengambil pasangan limit/remaining yang paling
masuk akal untuk dihitung persentasenya.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum

import httpx

logger = logging.getLogger(__name__)

# Endpoint ringan untuk validasi key (stock content list).
_VALIDATION_URL = "https://api.freepik.com/v1/resources"
_VALIDATION_PARAMS = {"limit": "1"}
_API_KEY_HEADER = "x-freepik-api-key"

_RATELIMIT_HEADER_RE = re.compile(r"(?:x[-_])?(?:freepik[-_])?(?:rate[-_]?limit|quota)", re.IGNORECASE)
_LIMIT_KEYWORDS = ("limit", "max", "total")
_REMAINING_KEYWORDS = ("remaining", "left", "available")
_USED_KEYWORDS = ("used", "consumed")


class KeyStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    FORBIDDEN = "forbidden"
    RATE_LIMITED = "rate_limited"
    UNKNOWN = "unknown"
    ERROR = "error"

    @property
    def emoji(self) -> str:
        return {
            KeyStatus.ACTIVE: "🟢",
            KeyStatus.INACTIVE: "🔴",
            KeyStatus.FORBIDDEN: "⛔",
            KeyStatus.RATE_LIMITED: "🟡",
            KeyStatus.UNKNOWN: "⚪",
            KeyStatus.ERROR: "⚠️",
        }[self]

    @property
    def label_id(self) -> str:
        return {
            KeyStatus.ACTIVE: "AKTIF",
            KeyStatus.INACTIVE: "TIDAK AKTIF",
            KeyStatus.FORBIDDEN: "DILARANG (forbidden)",
            KeyStatus.RATE_LIMITED: "AKTIF (kuota habis hari ini)",
            KeyStatus.UNKNOWN: "TIDAK DIKETAHUI",
            KeyStatus.ERROR: "ERROR",
        }[self]


@dataclass
class RateLimitInfo:
    """Informasi rate-limit yang berhasil diparse dari header response."""

    limit: int | None = None
    remaining: int | None = None
    used: int | None = None
    reset_seconds: int | None = None
    raw_headers: dict[str, str] = field(default_factory=dict)

    @property
    def percent_used(self) -> float | None:
        limit = self.limit
        used = self.used
        if used is None and limit is not None and self.remaining is not None:
            used = max(limit - self.remaining, 0)
        if limit is None or used is None or limit <= 0:
            return None
        return min(max((used / limit) * 100.0, 0.0), 100.0)

    @property
    def percent_remaining(self) -> float | None:
        pu = self.percent_used
        if pu is None:
            return None
        return max(0.0, 100.0 - pu)

    @property
    def has_data(self) -> bool:
        return self.limit is not None or self.remaining is not None or self.used is not None


@dataclass
class CheckResult:
    """Hasil pengecekan satu API key."""

    key_masked: str
    status: KeyStatus
    http_status: int | None = None
    message: str | None = None
    rate_limit: RateLimitInfo = field(default_factory=RateLimitInfo)
    request_id: str | None = None

    @property
    def is_active(self) -> bool:
        return self.status in (KeyStatus.ACTIVE, KeyStatus.RATE_LIMITED)


def mask_key(key: str) -> str:
    """Tampilkan hanya 4 char pertama & 4 char terakhir."""
    key = key.strip()
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}…{key[-4:]}"


def _parse_int(value: str) -> int | None:
    try:
        return int(float(value.strip()))
    except (TypeError, ValueError):
        return None


def parse_rate_limit_headers(headers: httpx.Headers | dict[str, str]) -> RateLimitInfo:
    """Cari header bernuansa rate-limit / quota dari response."""
    info = RateLimitInfo()
    matched: dict[str, str] = {}
    items = headers.items() if hasattr(headers, "items") else headers
    for name, value in items:
        if not _RATELIMIT_HEADER_RE.search(name):
            continue
        matched[name.lower()] = value
    info.raw_headers = matched

    for name, value in matched.items():
        lname = name.lower()
        parsed = _parse_int(value)
        if parsed is None:
            continue
        if "reset" in lname:
            info.reset_seconds = parsed
            continue
        if any(k in lname for k in _REMAINING_KEYWORDS):
            if info.remaining is None or parsed < info.remaining:
                info.remaining = parsed
            continue
        if any(k in lname for k in _USED_KEYWORDS):
            if info.used is None or parsed > info.used:
                info.used = parsed
            continue
        if any(k in lname for k in _LIMIT_KEYWORDS):
            if info.limit is None or parsed > info.limit:
                info.limit = parsed
            continue

    return info


def _classify(status_code: int) -> KeyStatus:
    if 200 <= status_code < 300:
        return KeyStatus.ACTIVE
    if status_code == 401:
        return KeyStatus.INACTIVE
    if status_code == 403:
        return KeyStatus.FORBIDDEN
    if status_code == 429:
        return KeyStatus.RATE_LIMITED
    return KeyStatus.UNKNOWN


async def check_key(
    api_key: str,
    *,
    client: httpx.AsyncClient | None = None,
    timeout: float = 15.0,
) -> CheckResult:
    """Cek satu Freepik API key. Aman dipanggil concurrent."""
    api_key = (api_key or "").strip()
    masked = mask_key(api_key)
    if not api_key:
        return CheckResult(key_masked=masked, status=KeyStatus.ERROR, message="Key kosong")

    own_client = client is None
    client = client or httpx.AsyncClient(timeout=timeout, follow_redirects=False)
    try:
        try:
            response = await client.get(
                _VALIDATION_URL,
                params=_VALIDATION_PARAMS,
                headers={
                    _API_KEY_HEADER: api_key,
                    "Accept": "application/json",
                    "User-Agent": "freepik-checker-bot/0.1 (+https://github.com/)",
                },
                timeout=timeout,
            )
        except httpx.TimeoutException as exc:
            return CheckResult(
                key_masked=masked, status=KeyStatus.ERROR, message=f"Timeout: {exc}"
            )
        except httpx.HTTPError as exc:
            return CheckResult(
                key_masked=masked, status=KeyStatus.ERROR, message=f"HTTP error: {exc}"
            )

        status = _classify(response.status_code)
        rate_limit = parse_rate_limit_headers(response.headers)
        message: str | None = None
        if status in (KeyStatus.INACTIVE, KeyStatus.FORBIDDEN, KeyStatus.RATE_LIMITED, KeyStatus.UNKNOWN):
            try:
                payload = response.json()
                message = payload.get("message") or payload.get("error") or None
            except (ValueError, httpx.DecodingError):
                message = (response.text or "").strip()[:300] or None

        return CheckResult(
            key_masked=masked,
            status=status,
            http_status=response.status_code,
            message=message,
            rate_limit=rate_limit,
            request_id=response.headers.get("x-request-id"),
        )
    finally:
        if own_client:
            await client.aclose()


def format_result(result: CheckResult, *, show_request_id: bool = False) -> str:
    """Format hasil pengecekan jadi pesan Telegram (Markdown V2-safe sederhana)."""
    lines: list[str] = []
    lines.append(f"{result.status.emoji} *{result.key_masked}* — {result.status.label_id}")
    if result.http_status is not None:
        lines.append(f"  • HTTP: `{result.http_status}`")

    rl = result.rate_limit
    if rl.has_data:
        if rl.limit is not None:
            lines.append(f"  • Limit: `{rl.limit}`")
        if rl.remaining is not None:
            lines.append(f"  • Sisa: `{rl.remaining}`")
        if rl.used is not None:
            lines.append(f"  • Terpakai: `{rl.used}`")
        pu = rl.percent_used
        pr = rl.percent_remaining
        if pu is not None and pr is not None:
            lines.append(f"  • Persentase: terpakai *{pu:.1f}%*, sisa *{pr:.1f}%*")
        if rl.reset_seconds is not None:
            lines.append(f"  • Reset dalam: `{rl.reset_seconds}` detik")
    else:
        if result.is_active:
            lines.append("  • Kuota: tidak terbaca dari header response")

    if result.message and result.status is not KeyStatus.ACTIVE:
        msg = result.message.replace("`", "'")
        if len(msg) > 200:
            msg = msg[:200] + "…"
        lines.append(f"  • Pesan: _{msg}_")

    if show_request_id and result.request_id:
        lines.append(f"  • Request ID: `{result.request_id}`")

    return "\n".join(lines)
