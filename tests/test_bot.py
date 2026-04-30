"""Unit tests untuk helper di bot.py (parsing, dsb.)."""

from __future__ import annotations

from freepik_checker_bot.bot import _format_summary, _split_keys
from freepik_checker_bot.freepik import CheckResult, KeyStatus, RateLimitInfo


def test_split_keys_dedup():
    text = "  FPSX_aaaaaaaaaaaaaaaa\nFPSX_aaaaaaaaaaaaaaaa\nFPSX_bbbbbbbbbbbbbbbb \n"
    out = _split_keys(text)
    assert out == ["FPSX_aaaaaaaaaaaaaaaa", "FPSX_bbbbbbbbbbbbbbbb"]


def test_split_keys_short_skipped():
    # token < 16 char dianggap bukan key
    out = _split_keys("short_token foo bar VALID_KEY_1234567890ABCDEF")
    assert out == ["VALID_KEY_1234567890ABCDEF"]


def test_format_summary():
    results = [
        CheckResult(key_masked="aaaa", status=KeyStatus.ACTIVE, http_status=200, rate_limit=RateLimitInfo()),
        CheckResult(key_masked="bbbb", status=KeyStatus.INACTIVE, http_status=401, rate_limit=RateLimitInfo()),
        CheckResult(key_masked="cccc", status=KeyStatus.RATE_LIMITED, http_status=429, rate_limit=RateLimitInfo()),
    ]
    out = _format_summary(results)
    assert "total `3`" in out
    assert "aktif `1`" in out
    assert "tidak aktif `1`" in out
    assert "kuota habis `1`" in out
