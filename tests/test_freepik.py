"""Unit tests untuk freepik_checker_bot.freepik."""

from __future__ import annotations

import httpx
import pytest
import respx

from freepik_checker_bot.freepik import (
    KeyStatus,
    check_key,
    format_result,
    mask_key,
    parse_rate_limit_headers,
)


def test_mask_key_short():
    assert mask_key("abcd") == "****"
    assert mask_key("abcdefgh") == "********"


def test_mask_key_long():
    assert mask_key("abcdefghijklmnop") == "abcd…mnop"


def test_parse_rate_limit_headers_standard():
    h = httpx.Headers(
        {
            "X-RateLimit-Limit": "100",
            "X-RateLimit-Remaining": "30",
            "X-RateLimit-Reset": "60",
            "Content-Type": "application/json",
        }
    )
    info = parse_rate_limit_headers(h)
    assert info.limit == 100
    assert info.remaining == 30
    assert info.reset_seconds == 60
    assert info.percent_used == pytest.approx(70.0)
    assert info.percent_remaining == pytest.approx(30.0)


def test_parse_rate_limit_headers_freepik_prefix():
    h = httpx.Headers(
        {
            "x-freepik-ratelimit-limit": "1000",
            "x-freepik-ratelimit-used": "250",
        }
    )
    info = parse_rate_limit_headers(h)
    assert info.limit == 1000
    assert info.used == 250
    assert info.percent_used == pytest.approx(25.0)


def test_parse_rate_limit_headers_none():
    h = httpx.Headers({"Content-Type": "application/json"})
    info = parse_rate_limit_headers(h)
    assert not info.has_data
    assert info.percent_used is None


@respx.mock
@pytest.mark.asyncio
async def test_check_key_active_with_limit():
    respx.get("https://api.freepik.com/v1/resources").mock(
        return_value=httpx.Response(
            200,
            json={"data": []},
            headers={
                "x-ratelimit-limit": "200",
                "x-ratelimit-remaining": "50",
            },
        )
    )
    result = await check_key("VALID_KEY_12345678ABCDEFG")
    assert result.status is KeyStatus.ACTIVE
    assert result.is_active
    assert result.rate_limit.limit == 200
    assert result.rate_limit.remaining == 50
    assert result.rate_limit.percent_used == pytest.approx(75.0)
    out = format_result(result)
    assert "AKTIF" in out
    assert "75.0" in out


@respx.mock
@pytest.mark.asyncio
async def test_check_key_invalid():
    respx.get("https://api.freepik.com/v1/resources").mock(
        return_value=httpx.Response(
            401,
            json={"message": "Unauthorized: API key invalid"},
        )
    )
    result = await check_key("INVALID_KEY_1234567890ABCD")
    assert result.status is KeyStatus.INACTIVE
    assert not result.is_active
    assert result.http_status == 401
    out = format_result(result)
    assert "TIDAK AKTIF" in out


@respx.mock
@pytest.mark.asyncio
async def test_check_key_rate_limited():
    respx.get("https://api.freepik.com/v1/resources").mock(
        return_value=httpx.Response(
            429,
            json={"message": "Too many requests"},
            headers={"x-ratelimit-limit": "100", "x-ratelimit-remaining": "0"},
        )
    )
    result = await check_key("VALID_BUT_THROTTLED_1234567890")
    assert result.status is KeyStatus.RATE_LIMITED
    assert result.is_active  # masih dianggap aktif
    assert result.rate_limit.percent_used == pytest.approx(100.0)


@respx.mock
@pytest.mark.asyncio
async def test_check_key_forbidden():
    respx.get("https://api.freepik.com/v1/resources").mock(
        return_value=httpx.Response(403, json={"message": "Forbidden"})
    )
    result = await check_key("FORBIDDEN_KEY_1234567890ABCD")
    assert result.status is KeyStatus.FORBIDDEN


@pytest.mark.asyncio
async def test_check_key_empty():
    result = await check_key("")
    assert result.status is KeyStatus.ERROR


@respx.mock
@pytest.mark.asyncio
async def test_check_key_timeout():
    respx.get("https://api.freepik.com/v1/resources").mock(side_effect=httpx.ReadTimeout("timeout"))
    result = await check_key("ANY_KEY_1234567890ABCDEFG")
    assert result.status is KeyStatus.ERROR
    assert "Timeout" in (result.message or "")
