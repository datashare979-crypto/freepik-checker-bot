"""Telegram bot entrypoint untuk mengecek Freepik API keys."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from collections.abc import Iterable
from io import BytesIO

import httpx
from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from .config import Settings, load_settings
from .freepik import CheckResult, check_key, format_result, mask_key
from .keygen import KeygenStatus, LoginMethod, generate_api_key

logger = logging.getLogger(__name__)

_KEY_LINE_RE = re.compile(r"[A-Za-z0-9_\-]{16,}")
_MAX_BULK_KEYS = 50
_MAX_FILE_BYTES = 256 * 1024  # 256 KiB

# State untuk conversation /generate
_GENERATE_PENDING: dict[int, dict[str, str]] = {}

START_TEXT = (
    "*Freepik API Key Checker & Generator*\n\n"
    "Bot ini mengecek apakah API key Freepik *aktif* dan menampilkan informasi *limit* "
    "serta *persentase* pemakaian (jika tersedia di response).\n\n"
    "*Cara pakai:*\n"
    "• `/check <api_key>` — cek satu key\n"
    "• `/check k1 k2 k3` — cek beberapa key sekaligus\n"
    "• Kirim file `.txt` (1 key per baris) — cek bulk (maks "
    f"{_MAX_BULK_KEYS} key per file)\n"
    "• `/generate` — generate API key baru dari akun Freepik/Magnific\n"
    "• `/help` — bantuan\n\n"
    "_Privacy: bot tidak menyimpan key atau kredensial Anda._"
)

HELP_TEXT = START_TEXT


def _is_authorized(settings: Settings, user_id: int | None) -> bool:
    if settings.is_public:
        return True
    return user_id is not None and user_id in settings.allowed_user_ids


def _split_keys(text: str) -> list[str]:
    """Ekstrak token mirip-API-key dari teks bebas."""
    out: list[str] = []
    seen: set[str] = set()
    for match in _KEY_LINE_RE.findall(text or ""):
        if match in seen:
            continue
        seen.add(match)
        out.append(match)
    return out


def _format_summary(results: list[CheckResult]) -> str:
    total = len(results)
    active = sum(1 for r in results if r.status.value == "active")
    rate_limited = sum(1 for r in results if r.status.value == "rate_limited")
    inactive = sum(1 for r in results if r.status.value == "inactive")
    forbidden = sum(1 for r in results if r.status.value == "forbidden")
    other = total - active - rate_limited - inactive - forbidden
    return (
        f"*Ringkasan:* total `{total}` | aktif `{active}` | "
        f"kuota habis `{rate_limited}` | tidak aktif `{inactive}` | "
        f"forbidden `{forbidden}` | lainnya `{other}`"
    )


async def _check_many(keys: Iterable[str], settings: Settings) -> list[CheckResult]:
    keys = list(keys)
    if not keys:
        return []
    async with httpx.AsyncClient(timeout=settings.http_timeout, follow_redirects=False) as client:
        tasks = [check_key(k, client=client, timeout=settings.http_timeout) for k in keys]
        return list(await asyncio.gather(*tasks))


async def _send_long_markdown(message, text: str) -> None:
    # Telegram caps at 4096 chars per message.
    chunk_size = 3500
    if len(text) <= chunk_size:
        await message.reply_text(text, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)
        return
    buf: list[str] = []
    cur_len = 0
    for line in text.split("\n"):
        if cur_len + len(line) + 1 > chunk_size:
            await message.reply_text("\n".join(buf), parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)
            buf = [line]
            cur_len = len(line) + 1
        else:
            buf.append(line)
            cur_len += len(line) + 1
    if buf:
        await message.reply_text("\n".join(buf), parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)


# ----- Handlers -----

async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    user_id = update.effective_user.id if update.effective_user else None
    if not _is_authorized(settings, user_id):
        await update.message.reply_text("Maaf, Anda tidak diizinkan menggunakan bot ini.")
        return
    await update.message.reply_text(START_TEXT, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)


async def help_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    user_id = update.effective_user.id if update.effective_user else None
    if not _is_authorized(settings, user_id):
        return
    await update.message.reply_text(HELP_TEXT, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)


async def check_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    user_id = update.effective_user.id if update.effective_user else None
    if not _is_authorized(settings, user_id):
        await update.message.reply_text("Maaf, Anda tidak diizinkan menggunakan bot ini.")
        return

    args = context.args or []
    keys: list[str] = []
    seen: set[str] = set()
    for arg in args:
        for k in _split_keys(arg):
            if k not in seen:
                seen.add(k)
                keys.append(k)

    if not keys:
        await update.message.reply_text(
            "Pakai: `/check <api_key>` (atau beberapa key dipisah spasi).",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if len(keys) > _MAX_BULK_KEYS:
        await update.message.reply_text(
            f"Terlalu banyak key sekaligus. Maksimum {_MAX_BULK_KEYS} per perintah."
        )
        return

    await update.message.chat.send_action(ChatAction.TYPING)
    results = await _check_many(keys, settings)
    body = "\n\n".join(format_result(r) for r in results)
    summary = _format_summary(results) if len(results) > 1 else None
    text = f"{summary}\n\n{body}" if summary else body
    await _send_long_markdown(update.message, text)


async def document_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    user_id = update.effective_user.id if update.effective_user else None
    if not _is_authorized(settings, user_id):
        return

    doc = update.message.document
    if doc is None:
        return
    if doc.file_size and doc.file_size > _MAX_FILE_BYTES:
        await update.message.reply_text(
            f"File terlalu besar (>{_MAX_FILE_BYTES // 1024} KiB). Kirim file lebih kecil."
        )
        return
    if doc.mime_type and not doc.mime_type.startswith("text/"):
        await update.message.reply_text(
            "Hanya file teks (`.txt`) yang didukung. Tulis 1 API key per baris.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    file = await doc.get_file()
    buf = BytesIO()
    await file.download_to_memory(out=buf)
    try:
        content = buf.getvalue().decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        await update.message.reply_text("Gagal membaca isi file. Pastikan file teks UTF-8.")
        return

    keys = _split_keys(content)
    if not keys:
        await update.message.reply_text("Tidak menemukan API key di file. Tulis 1 key per baris.")
        return
    if len(keys) > _MAX_BULK_KEYS:
        await update.message.reply_text(
            f"File berisi {len(keys)} key — hanya {_MAX_BULK_KEYS} pertama yang akan dicek."
        )
        keys = keys[:_MAX_BULK_KEYS]

    await update.message.chat.send_action(ChatAction.TYPING)
    notice = await update.message.reply_text(
        f"⏳ Mengecek `{len(keys)}` key…", parse_mode=ParseMode.MARKDOWN
    )
    results = await _check_many(keys, settings)
    body = "\n\n".join(format_result(r) for r in results)
    summary = _format_summary(results)
    with contextlib.suppress(Exception):
        await notice.delete()
    await _send_long_markdown(update.message, f"{summary}\n\n{body}")


async def text_fallback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Jika user paste 1+ key tanpa command, langsung cek."""
    settings: Settings = context.application.bot_data["settings"]
    user_id = update.effective_user.id if update.effective_user else None
    if not _is_authorized(settings, user_id):
        return
    text = update.message.text or ""
    keys = _split_keys(text)
    if not keys:
        await update.message.reply_text(
            "Kirim `/check <api_key>` atau upload file `.txt` berisi key.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return
    if len(keys) > _MAX_BULK_KEYS:
        keys = keys[:_MAX_BULK_KEYS]
    await update.message.chat.send_action(ChatAction.TYPING)
    results = await _check_many(keys, settings)
    body = "\n\n".join(format_result(r) for r in results)
    summary = _format_summary(results) if len(results) > 1 else None
    text_out = f"{summary}\n\n{body}" if summary else body
    await _send_long_markdown(update.message, text_out)


async def generate_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler /generate — mulai proses generate API key."""
    settings: Settings = context.application.bot_data["settings"]
    user_id = update.effective_user.id if update.effective_user else None
    if not _is_authorized(settings, user_id):
        await update.message.reply_text("Maaf, Anda tidak diizinkan menggunakan bot ini.")
        return

    args = context.args or []
    if len(args) >= 2:
        # /generate email password [method]
        email = args[0]
        password = args[1]
        method_str = args[2] if len(args) > 2 else "google"
        method = LoginMethod.EMAIL if method_str.lower() == "email" else LoginMethod.GOOGLE
        await _do_generate(update, email, password, method)
    elif len(args) == 1:
        # /generate email — ask for password next
        if user_id is not None:
            _GENERATE_PENDING[user_id] = {"email": args[0], "step": "password"}
        await update.message.reply_text(
            "Kirim *password* Anda (pesan akan dihapus setelah dibaca untuk keamanan).",
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        # /generate — ask for email
        if user_id is not None:
            _GENERATE_PENDING[user_id] = {"step": "email"}
        await update.message.reply_text(
            "*Generate Freepik API Key*\n\n"
            "Kirim *email* akun Freepik/Magnific Anda.\n"
            "Atau pakai format:\n"
            "`/generate email password`\n"
            "`/generate email password google`\n"
            "`/generate email password email`\n\n"
            "⚠️ _Kredensial tidak disimpan dan hanya dipakai untuk sesi login ini._",
            parse_mode=ParseMode.MARKDOWN,
        )


async def generate_conversation_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle pesan lanjutan untuk flow /generate (email/password step)."""
    user_id = update.effective_user.id if update.effective_user else None
    if user_id is None or user_id not in _GENERATE_PENDING:
        return

    settings: Settings = context.application.bot_data["settings"]
    if not _is_authorized(settings, user_id):
        return

    state = _GENERATE_PENDING[user_id]
    text = (update.message.text or "").strip()
    if not text:
        return

    step = state.get("step")
    if step == "email":
        state["email"] = text
        state["step"] = "password"
        await update.message.reply_text(
            "Kirim *password* Anda.\n"
            "_Pesan akan dihapus setelah dibaca untuk keamanan._",
            parse_mode=ParseMode.MARKDOWN,
        )
    elif step == "password":
        password = text
        # Delete the password message for security
        with contextlib.suppress(Exception):
            await update.message.delete()

        email = state.get("email", "")
        del _GENERATE_PENDING[user_id]

        # Ask for method
        state_method = state.get("method")
        method = LoginMethod.GOOGLE if not state_method else LoginMethod(state_method)
        await _do_generate(update, email, password, method)
    elif step == "method":
        method_str = text.lower()
        method = LoginMethod.EMAIL if method_str == "email" else LoginMethod.GOOGLE
        email = state.get("email", "")
        password = state.get("password", "")
        del _GENERATE_PENDING[user_id]
        await _do_generate(update, email, password, method)


def _format_keygen_status(status: KeygenStatus) -> str:
    return {
        KeygenStatus.SUCCESS: "\U0001f7e2 BERHASIL",
        KeygenStatus.LOGIN_FAILED: "\U0001f534 LOGIN GAGAL",
        KeygenStatus.CAPTCHA_BLOCKED: "\U0001f6ab CAPTCHA",
        KeygenStatus.GENERATE_FAILED: "\U0001f7e1 GAGAL GENERATE",
        KeygenStatus.TIMEOUT: "\u23f0 TIMEOUT",
        KeygenStatus.ERROR: "\u26a0\ufe0f ERROR",
    }.get(status, "UNKNOWN")


async def _do_generate(update: Update, email: str, password: str, method: LoginMethod) -> None:
    """Execute API key generation."""
    status_msg = await update.effective_message.reply_text(
        "\u23f3 Memulai proses generate API key...\n"
        "Ini bisa memakan waktu 30-60 detik.\n"
        f"Login method: *{method.value}*",
        parse_mode=ParseMode.MARKDOWN,
    )

    result = await generate_api_key(email, password, method, headless=True)

    status_label = _format_keygen_status(result.status)
    lines: list[str] = [f"*Generate API Key*\n\n{status_label}"]

    if result.api_key:
        lines.append(f"\nAPI Key:\n`{result.api_key}`")
        lines.append("\n_Salin key di atas dan simpan dengan aman._")
    if result.message:
        lines.append(f"\n_{result.message}_")

    with contextlib.suppress(Exception):
        await status_msg.delete()

    await update.effective_message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.MARKDOWN,
    )


async def _generate_or_fallback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Route private-chat text to generate flow or text fallback."""
    user_id = update.effective_user.id if update.effective_user else None
    if user_id is not None and user_id in _GENERATE_PENDING:
        await generate_conversation_handler(update, context)
    else:
        await text_fallback_handler(update, context)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled error: %s", context.error)
    if isinstance(update, Update) and update.effective_message:
        with contextlib.suppress(Exception):
            await update.effective_message.reply_text("Terjadi error tak terduga. Coba lagi sebentar lagi.")


def build_application(settings: Settings) -> Application:
    app = Application.builder().token(settings.bot_token).build()
    app.bot_data["settings"] = settings
    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("help", help_handler))
    app.add_handler(CommandHandler("check", check_command_handler))
    app.add_handler(CommandHandler("generate", generate_handler))
    app.add_handler(MessageHandler(filters.Document.ALL, document_handler))
    # Register generate conversation handler before text fallback
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
            _generate_or_fallback,
        )
    )
    # Keep text fallback for group chats
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & ~filters.ChatType.PRIVATE,
            text_fallback_handler,
        )
    )
    app.add_error_handler(error_handler)
    return app


def main() -> None:
    load_dotenv()
    settings = load_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # Hindari spam dari httpx client logs.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logger.info(
        "Bot start. Mode: %s. Authorized users: %s",
        "public" if settings.is_public else "restricted",
        "all" if settings.is_public else sorted(settings.allowed_user_ids),
    )
    # Sanity log — tidak menampilkan token.
    logger.debug("Loaded settings (token masked: %s)", mask_key(settings.bot_token))
    app = build_application(settings)
    app.run_polling(close_loop=False)


if __name__ == "__main__":
    main()
