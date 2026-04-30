# 🤖 Playbook Devin — Maintenance Bot Freepik API Key Checker

> **Cara pakai file ini:** mulai session Devin baru (di akun mana pun), lalu **paste seluruh isi file ini** sebagai pesan pertama. Devin akan otomatis paham project, lalu tanya ke Anda mau update / service apa yang dilakukan hari ini.

---

## 📋 Konteks Project (BACA INI DULU SEBELUM ACTION)

Saya sudah punya bot Telegram pengecek Freepik API key yang **sudah jalan production** di Railway. Berikut state-nya:

| Item | Value |
|------|-------|
| **Repo GitHub** | https://github.com/datashare979-crypto/freepik-checker-bot |
| **Bot Telegram** | [@Cheker_Apikey_Bot](https://t.me/Cheker_Apikey_Bot) |
| **Hosting** | Railway (project: `creative-courtesy`, service: `freepik-checker-bot`) |
| **Branch utama** | `main` (auto-deploy ke Railway tiap push) |
| **Bahasa/Framework** | Python 3.10+ / `python-telegram-bot` v21+ / `httpx` |
| **CI** | GitHub Actions, 3.10/3.11/3.12, ruff + pytest |

### Apa yang dilakukan bot

- `/check <api_key>` → cek 1 key Freepik, balas: aktif/tidak + limit + sisa + persentase.
- Paste banyak key (1 per baris) di chat → bulk check.
- Upload file `.txt` berisi key (1 per baris) → bulk check, balasan dengan ringkasan.
- Hit endpoint `GET https://api.freepik.com/v1/resources?limit=1` dengan header `x-freepik-api-key`. Status berdasarkan HTTP code, kuota dari header `x-ratelimit-*` (defensive regex).
- Output di-mask: `FPSX…9319` — key asli tidak pernah dibalas user.

### Struktur kode

```
src/freepik_checker_bot/
  __init__.py
  config.py     # load_settings() membaca env: TELEGRAM_BOT_TOKEN, ALLOWED_USER_IDS, HTTP_TIMEOUT, LOG_LEVEL
  freepik.py    # check_freepik_key(), check_many() — logic API + rate-limit parsing + mask_key()
  bot.py        # PTB Application + handler /start, /help, /check, document_handler, text_fallback_handler
tests/
  test_freepik.py  # 14 test (semua pass)
  test_bot.py
.github/workflows/ci.yml
Procfile, railway.toml, nixpacks.toml, Dockerfile
.env.example, README.md, LICENSE
```

### Env vars (di Railway → tab Variables)

| Var | Wajib | Default | Keterangan |
|-----|:-----:|---------|-----------|
| `TELEGRAM_BOT_TOKEN` | ✅ | — | Token @BotFather |
| `ALLOWED_USER_IDS` | — | (kosong) | Comma-separated user id, kosong = semua user boleh |
| `HTTP_TIMEOUT` | — | `15` | Detik |
| `LOG_LEVEL` | — | `INFO` | DEBUG/INFO/WARNING/ERROR |

---

## 🛠️ Common Maintenance Tasks (referensi cepat untuk Devin)

### 1. Tambah / ubah fitur

- Buat branch baru: `git checkout -b devin/$(date +%s)-fitur-X`
- Edit kode di `src/freepik_checker_bot/`
- Tambah test di `tests/`
- `pip install -e ".[dev]"` lalu `ruff check .` + `pytest -q` harus pass
- Push + buka PR ke `main`. CI 3.10/3.11/3.12 harus hijau sebelum merge.
- Setelah merge → Railway auto-deploy. Cek **Deploy Logs** untuk `Application started`.

### 2. Update dependency

- Edit `pyproject.toml` (block `[project.dependencies]`).
- Test lokal, commit, PR, merge.

### 3. Rotate / ganti `TELEGRAM_BOT_TOKEN`

- Railway → service → tab **Variables** → ubah value → save (auto-redeploy).
- Tidak ada perubahan kode.

### 4. Hentikan / restart bot

- Railway → service → klik tiga titik di deployment → **Redeploy** atau **Remove**.
- Untuk pause permanen: tab **Settings → Service → Disable**.

### 5. Cek status / logs

- Railway → service → **Deployments** → klik deployment terbaru → tab **Deploy Logs**.
- Health: di Telegram, kirim `/start` ke [@Cheker_Apikey_Bot](https://t.me/Cheker_Apikey_Bot).

### 6. Debug bot tidak respons

Urutan yang paling sering:
1. Cek Railway service status — Active / Crashed / Removed?
2. Cek Deploy Logs — ada `RuntimeError`? `telegram.error.InvalidToken`?
3. Cek tab Variables — `TELEGRAM_BOT_TOKEN` ada & benar?
4. Pastikan **hanya 1 instance** yang jalan untuk 1 token (Railway `numReplicas = 1`, tidak ada bot lokal lain).
5. Cek limit Freepik account — kalau habis, semua key akan return 429.

### 7. Service berkala (saran)

| Frekuensi | Yang dicek |
|-----------|------------|
| Mingguan | `/start` di Telegram untuk smoke test, lihat last deployment Railway tetap "Active". |
| Bulanan | Update dependency (`pip list --outdated` di clone lokal, PR upgrade). Cek credit Railway tersisa di pojok kanan atas dashboard. |
| Saat Telegram/Freepik API berubah | Pantau changelog: https://core.telegram.org/bots/api & https://docs.freepik.com. |

---

## 🔐 Secret yang dibutuhkan Devin (jika ada task yang butuh)

Kalau task melibatkan testing langsung ke Telegram/Freepik, Devin perlu:

- `TELEGRAM_BOT_TOKEN` (sama dengan di Railway) — type `plain`, save_scope `org` atau `user`
- `FREEPIK_TEST_API_KEY` — 1 key Freepik valid milik saya untuk smoke test, type `plain`

Kalau cuma edit kode + push (tanpa test runtime), tidak perlu secret apapun.

---

## ▶️ AKSI YANG SAYA INGIN DEVIN LAKUKAN HARI INI

**Tolong tanyakan ke saya dulu sebelum mulai action**, dengan opsi pilihan berikut:

> Halo! Saya sudah baca konteks project bot Freepik checker Anda. Hari ini Anda mau saya bantu yang mana?
>
> 1. **Update fitur** — apa yang ingin ditambah/diubah? (mis. command admin baru, persistent storage daftar key, notifikasi limit hampir habis, integrasi DB, dll)
> 2. **Service berkala / health check** — saya cek status Railway, run test, scan dependency outdated, dan laporkan apakah ada yang perlu di-upgrade.
> 3. **Bug fix** — ada bug yang Anda alami? Tolong jelaskan gejalanya.
> 4. **Refactor / cleanup** — tidak ada perubahan fitur, hanya rapikan kode/test/docs.
> 5. **Migrasi hosting** — pindah dari Railway ke host lain (Fly.io, VPS, Docker registry, dll).
> 6. **Lainnya** — jelaskan saja apa yang Anda butuhkan, saya akan lihat apakah feasible.

Setelah saya jawab, baru mulai planning + eksekusi sesuai standar (todo list, branch baru, PR, CI hijau).

---

## 📎 Referensi cepat (link yang sering dipakai)

- Repo: https://github.com/datashare979-crypto/freepik-checker-bot
- PR list: https://github.com/datashare979-crypto/freepik-checker-bot/pulls
- Bot: https://t.me/Cheker_Apikey_Bot
- Railway dashboard: https://railway.com/dashboard (login akun saya, project `creative-courtesy`)
- Freepik API docs: https://docs.freepik.com
- python-telegram-bot docs: https://docs.python-telegram-bot.org/
- @BotFather (untuk rotate token, ubah deskripsi, dll): https://t.me/BotFather

---

*File ini dibuat oleh Devin (session sebelumnya) sebagai handoff playbook. Update file ini di repo kalau ada perubahan besar di project supaya session Devin berikutnya tetap up-to-date.*
