"""Freepik/Magnific API key generator via Playwright browser automation.

Automates the login flow (Google OAuth or email) and navigates to the
developer dashboard to generate an API key.
"""

from __future__ import annotations

import asyncio
import logging
import random
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

_LOGIN_URL = "https://magnific.com/log-in?client_id=magnific&lang=en"
_DASHBOARD_URL = "https://magnific.com/developers/dashboard"
_API_KEY_URL = "https://magnific.com/developers/dashboard/api-key"


class LoginMethod(str, Enum):
    GOOGLE = "google"
    EMAIL = "email"


class KeygenStatus(str, Enum):
    SUCCESS = "success"
    LOGIN_FAILED = "login_failed"
    CAPTCHA_BLOCKED = "captcha_blocked"
    GENERATE_FAILED = "generate_failed"
    TIMEOUT = "timeout"
    ERROR = "error"


@dataclass
class KeygenResult:
    status: KeygenStatus
    api_key: str | None = None
    message: str | None = None


async def _human_delay(min_ms: int = 500, max_ms: int = 1500) -> None:
    """Add a random human-like delay."""
    await asyncio.sleep(random.randint(min_ms, max_ms) / 1000.0)


async def _type_slowly(page: object, selector: str, text: str) -> None:
    """Type text character by character with random delays."""
    await page.click(selector)  # type: ignore[union-attr]
    await _human_delay(200, 400)
    for char in text:
        await page.keyboard.type(char, delay=random.randint(50, 150))  # type: ignore[union-attr]
    await _human_delay(300, 600)


async def _google_login(page: object, email: str, password: str) -> bool:
    """Handle Google OAuth login flow."""
    try:
        # Click "Continue with Google"
        google_btn = await page.wait_for_selector(  # type: ignore[union-attr]
            'button:has-text("Google"), a:has-text("Google"), '
            '[data-testid*="google"], [class*="google"]',
            timeout=10000,
        )
        if not google_btn:
            logger.error("Google login button not found")
            return False
        await _human_delay(500, 1000)
        await google_btn.click()

        # Wait for Google login page
        await page.wait_for_url("**/accounts.google.com/**", timeout=15000)  # type: ignore[union-attr]
        await _human_delay(1000, 2000)

        # Enter email
        email_input = await page.wait_for_selector(  # type: ignore[union-attr]
            'input[type="email"]', timeout=10000
        )
        if not email_input:
            logger.error("Google email input not found")
            return False
        await _type_slowly(page, 'input[type="email"]', email)
        await _human_delay(300, 700)

        # Click Next
        next_btn = await page.wait_for_selector(  # type: ignore[union-attr]
            '#identifierNext, button:has-text("Next"), button:has-text("Berikutnya")',
            timeout=5000,
        )
        if next_btn:
            await next_btn.click()
        else:
            await page.keyboard.press("Enter")  # type: ignore[union-attr]

        await _human_delay(2000, 3000)

        # Enter password
        password_input = await page.wait_for_selector(  # type: ignore[union-attr]
            'input[type="password"]', timeout=15000
        )
        if not password_input:
            logger.error("Google password input not found")
            return False
        await _type_slowly(page, 'input[type="password"]', password)
        await _human_delay(300, 700)

        # Click Next (password)
        pass_next = await page.wait_for_selector(  # type: ignore[union-attr]
            '#passwordNext, button:has-text("Next"), button:has-text("Berikutnya")',
            timeout=5000,
        )
        if pass_next:
            await pass_next.click()
        else:
            await page.keyboard.press("Enter")  # type: ignore[union-attr]

        # Wait for redirect back to magnific.com
        await _human_delay(2000, 4000)
        try:
            await page.wait_for_url(  # type: ignore[union-attr]
                "**/magnific.com/**", timeout=30000
            )
        except Exception:
            current_url = page.url  # type: ignore[union-attr]
            logger.warning("After Google login, current URL: %s", current_url)
            if "accounts.google.com" in current_url:
                logger.error("Still on Google page — login may have failed or needs verification")
                return False

        return True

    except Exception:
        logger.exception("Google login flow failed")
        return False


async def _email_login(page: object, email: str, password: str) -> bool:
    """Handle Magnific email login flow."""
    try:
        # Click "Continue with email"
        email_btn = await page.wait_for_selector(  # type: ignore[union-attr]
            'button:has-text("email"), a:has-text("email"), '
            '[data-testid*="email"]',
            timeout=10000,
        )
        if not email_btn:
            logger.error("Email login button not found")
            return False
        await _human_delay(500, 1000)
        await email_btn.click()
        await _human_delay(1000, 2000)

        # Enter email
        email_input = await page.wait_for_selector(  # type: ignore[union-attr]
            'input[type="email"], input[name="email"], input[placeholder*="email" i]',
            timeout=10000,
        )
        if not email_input:
            logger.error("Email input field not found")
            return False
        await _type_slowly(
            page,
            'input[type="email"], input[name="email"], input[placeholder*="email" i]',
            email,
        )
        await _human_delay(300, 700)

        # Enter password
        password_input = await page.wait_for_selector(  # type: ignore[union-attr]
            'input[type="password"], input[name="password"]',
            timeout=10000,
        )
        if password_input:
            await _type_slowly(
                page,
                'input[type="password"], input[name="password"]',
                password,
            )
            await _human_delay(300, 700)

        # Submit
        submit_btn = await page.query_selector(  # type: ignore[union-attr]
            'button[type="submit"], button:has-text("Log in"), '
            'button:has-text("Sign in"), button:has-text("Continue")'
        )
        if submit_btn:
            await submit_btn.click()
        else:
            await page.keyboard.press("Enter")  # type: ignore[union-attr]

        await _human_delay(3000, 5000)
        return True

    except Exception:
        logger.exception("Email login flow failed")
        return False


async def _navigate_and_generate_key(page: object) -> str | None:
    """Navigate to the API dashboard and generate a key."""
    try:
        # Navigate to API key dashboard
        await page.goto(_API_KEY_URL, wait_until="domcontentloaded")  # type: ignore[union-attr]
        await _human_delay(2000, 3000)

        # Check if we're on the dashboard or redirected to login
        current_url = page.url  # type: ignore[union-attr]
        if "log-in" in current_url:
            logger.error("Redirected to login — session not valid")
            return None

        # Try the dashboard URL too
        if "dashboard" not in current_url:
            await page.goto(_DASHBOARD_URL, wait_until="domcontentloaded")  # type: ignore[union-attr]
            await _human_delay(2000, 3000)

        # Try to find API key that's already displayed
        api_key = await _try_extract_key_from_page(page)
        if api_key:
            return api_key

        # Look for "Generate" button and click it
        generate_btn = await page.query_selector(  # type: ignore[union-attr]
            'button:has-text("Generate"), button:has-text("Create"), '
            'button:has-text("Get API key"), button:has-text("Generate API key"), '
            'a:has-text("Generate"), a:has-text("Get started"), '
            'button:has-text("Buat"), button:has-text("Buat API key")'
        )
        if generate_btn:
            logger.info("Found generate button, clicking...")
            await _human_delay(500, 1000)
            await generate_btn.click()
            await _human_delay(3000, 5000)

            # Try to extract key after generation
            api_key = await _try_extract_key_from_page(page)
            if api_key:
                return api_key

        # Try to find "Get started" or setup link
        get_started = await page.query_selector(  # type: ignore[union-attr]
            'a:has-text("Get started"), button:has-text("Get started"), '
            'a:has-text("Mulai"), button:has-text("Mulai")'
        )
        if get_started:
            logger.info("Found 'Get started' link, clicking...")
            await get_started.click()
            await _human_delay(3000, 5000)
            api_key = await _try_extract_key_from_page(page)
            if api_key:
                return api_key

        logger.error("Could not find or generate API key. Page URL: %s", page.url)  # type: ignore[union-attr]
        return None

    except Exception:
        logger.exception("Failed to navigate/generate API key")
        return None


async def _try_extract_key_from_page(page: object) -> str | None:
    """Try to find an API key displayed on the page."""
    import re

    try:
        # Try to find key in visible text elements
        key_elements = await page.query_selector_all(  # type: ignore[union-attr]
            'input[readonly], input[type="text"][value], '
            '[class*="key"], [class*="api-key"], [class*="apikey"], '
            '[data-testid*="key"], code, pre, '
            '[class*="token"], [class*="secret"]'
        )
        for elem in key_elements:
            value = await elem.get_attribute("value")
            if not value:
                value = await elem.inner_text()
            if value and re.match(r"^[A-Za-z0-9_\-]{16,}$", value.strip()):
                logger.info("Found API key on page (length=%d)", len(value.strip()))
                return value.strip()

        # Try to find key via clipboard (some sites have a copy button)
        copy_btn = await page.query_selector(  # type: ignore[union-attr]
            'button:has-text("Copy"), button[aria-label*="copy" i], '
            '[class*="copy"], [data-testid*="copy"]'
        )
        if copy_btn:
            await copy_btn.click()
            await _human_delay(500, 1000)
            clipboard = await page.evaluate("navigator.clipboard.readText()")  # type: ignore[union-attr]
            if clipboard and re.match(r"^[A-Za-z0-9_\-]{16,}$", clipboard.strip()):
                return clipboard.strip()

        # Scan all text content for key-like patterns
        all_text = await page.inner_text("body")  # type: ignore[union-attr]
        key_pattern = re.compile(r"(?:FPSK|fpsk|magnific)[A-Za-z0-9_\-]{20,}")
        matches = key_pattern.findall(all_text)
        if matches:
            return matches[0].strip()

    except Exception:
        logger.exception("Failed to extract API key from page")

    return None


async def generate_api_key(
    email: str,
    password: str,
    method: LoginMethod = LoginMethod.GOOGLE,
    *,
    headless: bool = True,
    timeout_seconds: int = 120,
) -> KeygenResult:
    """Generate a Freepik/Magnific API key using browser automation.

    Args:
        email: Login email (Google or Magnific account).
        password: Login password.
        method: Login method (google or email).
        headless: Run browser in headless mode.
        timeout_seconds: Overall timeout for the entire operation.

    Returns:
        KeygenResult with status and API key (if successful).
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return KeygenResult(
            status=KeygenStatus.ERROR,
            message="Playwright belum terinstall. Jalankan: pip install playwright && python -m playwright install chromium",
        )

    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=headless,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                ],
            )
            context = await browser.new_context(
                viewport={"width": 1280, "height": 720},
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
                locale="en-US",
                timezone_id="America/New_York",
            )

            # Anti-detection: remove webdriver flag
            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                Object.defineProperty(navigator, 'plugins', {
                    get: () => [1, 2, 3, 4, 5]
                });
                Object.defineProperty(navigator, 'languages', {
                    get: () => ['en-US', 'en']
                });
                window.chrome = { runtime: {} };
            """)

            page = await context.new_page()
            page.set_default_timeout(timeout_seconds * 1000)

            # Navigate to login page
            logger.info("Navigating to login page: %s", _LOGIN_URL)
            await page.goto(_LOGIN_URL, wait_until="domcontentloaded")
            await _human_delay(2000, 3000)

            # Perform login
            login_ok = False
            if method == LoginMethod.GOOGLE:
                logger.info("Attempting Google login for %s", email)
                login_ok = await _google_login(page, email, password)
            else:
                logger.info("Attempting email login for %s", email)
                login_ok = await _email_login(page, email, password)

            if not login_ok:
                # Check if blocked by captcha
                page_content = await page.content()
                if "captcha" in page_content.lower() or "recaptcha" in page_content.lower():
                    await browser.close()
                    return KeygenResult(
                        status=KeygenStatus.CAPTCHA_BLOCKED,
                        message="Login diblokir oleh CAPTCHA. Coba lagi nanti atau gunakan IP/VPN berbeda.",
                    )
                await browser.close()
                return KeygenResult(
                    status=KeygenStatus.LOGIN_FAILED,
                    message="Login gagal. Periksa email dan password. "
                    "Jika menggunakan Google login, pastikan akun tidak memerlukan 2FA.",
                )

            logger.info("Login successful, navigating to API dashboard...")
            await _human_delay(1000, 2000)

            # Generate API key
            api_key = await _navigate_and_generate_key(page)

            await browser.close()

            if api_key:
                return KeygenResult(
                    status=KeygenStatus.SUCCESS,
                    api_key=api_key,
                    message="API key berhasil di-generate!",
                )
            return KeygenResult(
                status=KeygenStatus.GENERATE_FAILED,
                message=(
                    "Login berhasil tapi gagal generate API key. "
                    "Kemungkinan halaman dashboard berubah atau akun belum memenuhi syarat."
                ),
            )

    except asyncio.TimeoutError:
        return KeygenResult(
            status=KeygenStatus.TIMEOUT,
            message=f"Timeout setelah {timeout_seconds} detik. Coba lagi.",
        )
    except Exception as exc:
        logger.exception("Unexpected error during keygen")
        return KeygenResult(
            status=KeygenStatus.ERROR,
            message=f"Error tidak terduga: {exc}",
        )
