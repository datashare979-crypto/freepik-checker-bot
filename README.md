# Freepik API Key Checker — Telegram Bot

Bot Telegram untuk **mengecek apakah Freepik API key aktif atau tidak**, lengkap dengan
informasi **limit** dan **persentase** pemakaian (jika tersedia di response Freepik).

## Fitur

- `/check <api_key>` — cek 1 key
- `/check k1 k2 k3` — cek beberapa key sekaligus
- Upload file `.txt` (1 key per baris) — cek bulk (default maks 50 key per file)
- Paste key langsung di chat — bot otomatis mendeteksi & cek
- Output: status (AKTIF / TIDAK AKTIF / KUOTA HABIS / FORBIDDEN), limit, sisa, **persentase terpakai & sisa**
- API key di-mask di output (`abcd…wxyz`) supaya aman dipakai di grup
- Opsional: batasi user yang bisa pakai bot via `ALLOWED_USER_IDS`

## Bagaimana cara cek key & limit?

Bot melakukan satu request ringan ke `GET https://api.freepik.com/v1/resources?limit=1`
dengan header `x-freepik-api-key`. Klasifikasi status:

| HTTP | Arti                                      |
|------|-------------------------------------------|
| 2xx  | AKTIF                                     |
| 401  | TIDAK AKTIF (key invalid / dinonaktifkan) |
| 403  | FORBIDDEN (tidak punya akses)             |
| 429  | AKTIF tapi kuota habis hari ini           |
| lain | UNKNOWN                                   |

Untuk **limit & persentase**, bot membaca header response yang menyerupai
`x-ratelimit-*`, `x-freepik-ratelimit-*`, atau `*quota*` (case-insensitive)
lalu menghitung `% terpakai = used / limit * 100`. Bila Freepik tidak mengirim
header rate-limit pada response, bot akan tetap melaporkan status aktif/tidaknya
dengan catatan _"Kuota: tidak terbaca dari header response"_.

## Quick start

### 1. Buat bot Telegram
1. Buka [@BotFather](https://t.me/BotFather) di Telegram → `/newbot` → ikuti instruksi.
2. Simpan **bot token** yang diberikan.

### 2. Dapatkan Freepik API key
- Daftar di https://www.freepik.com/api → buat API key di
  https://www.freepik.com/developers/dashboard/api-key

### 3. Jalankan bot lokal

```bash
git clone https://github.com/datashare979-crypto/freepik-checker-bot.git
cd freepik-checker-bot

python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env
# Edit .env, isi TELEGRAM_BOT_TOKEN

freepik-checker-bot
```

Buka chat dengan bot Anda di Telegram, ketik `/start`, lalu coba `/check <api_key>`.

### 4. (Opsional) Deploy

Bot ini berjalan via long-polling, jadi tidak butuh URL publik. Beberapa pilihan:

- **VPS / Docker**: jalankan `freepik-checker-bot` di tmux/systemd.
- **Railway / Fly.io / Render**: set env var `TELEGRAM_BOT_TOKEN`, jalankan command yang sama.

## Konfigurasi

Semua via environment variable (atau file `.env`):

| Variable             | Wajib | Default | Keterangan                                                      |
|----------------------|:-----:|---------|-----------------------------------------------------------------|
| `TELEGRAM_BOT_TOKEN` |  ✅   | —       | Token dari @BotFather.                                          |
| `ALLOWED_USER_IDS`   |   —   | (kosong)| Batasi siapa yang boleh pakai. Contoh: `123,456`. Kosong = bebas.|
| `HTTP_TIMEOUT`       |   —   | `15`    | Timeout request ke Freepik (detik).                             |
| `LOG_LEVEL`          |   —   | `INFO`  | `DEBUG` / `INFO` / `WARNING` / `ERROR`.                         |

## Development

```bash
pip install -e ".[dev]"
ruff check .
pytest -q
```

## Privacy & keamanan

- Bot **tidak** menyimpan, melakukan log, atau meneruskan API key Anda. Key hanya
  dipakai sekali untuk request ke `api.freepik.com`, lalu dibuang.
- Semua respons ke user menampilkan key dalam bentuk **mask** (4 char depan + 4 char belakang).
- Untuk pemakaian di grup, set `ALLOWED_USER_IDS` agar hanya user terpercaya yang bisa pakai.

## Lisensi

MIT.
