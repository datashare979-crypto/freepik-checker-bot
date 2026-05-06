# Freepik API Key Checker & Generator — Telegram Bot

Bot Telegram untuk **mengecek apakah Freepik API key aktif atau tidak**, lengkap dengan
informasi **limit** dan **persentase** pemakaian (jika tersedia di response Freepik).
Selain itu, bot juga bisa **generate API key baru** secara otomatis menggunakan
browser automation (Playwright).

## Fitur

### Cek API Key
- `/check <api_key>` — cek 1 key
- `/check k1 k2 k3` — cek beberapa key sekaligus
- Upload file `.txt` (1 key per baris) — cek bulk (default maks 50 key per file)
- Paste key langsung di chat — bot otomatis mendeteksi & cek
- Output: status (AKTIF / TIDAK AKTIF / KUOTA HABIS / FORBIDDEN), limit, sisa, **persentase terpakai & sisa**
- API key di-mask di output (`abcd…wxyz`) supaya aman dipakai di grup
- Opsional: batasi user yang bisa pakai bot via `ALLOWED_USER_IDS`

### Generate API Key (baru!)
- `/generate` — wizard interaktif (bot tanya email → password)
- `/generate email password` — langsung generate via Google login
- `/generate email password email` — generate via email login
- Bot login ke Freepik/Magnific menggunakan Playwright (headless browser)
- Otomatis navigasi ke dashboard → generate API key → kirim ke user
- Kredensial **tidak disimpan** — hanya dipakai untuk sesi login itu saja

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
python -m playwright install chromium
python -m playwright install-deps

cp .env.example .env
# Edit .env, isi TELEGRAM_BOT_TOKEN

freepik-checker-bot
```

Buka chat dengan bot Anda di Telegram, ketik `/start`, lalu coba `/check <api_key>`
atau `/generate` untuk generate API key baru.

### 4. Deploy permanen

Bot ini pakai Telegram long-polling, jadi tidak butuh public URL.

#### Opsi A — Railway (paling cepat, auto-deploy dari GitHub)

Repo sudah berisi `railway.toml`, `nixpacks.toml`, dan `Procfile`, jadi tinggal:

1. Daftar/login di https://railway.com.
2. Klik **New Project** → **Deploy from GitHub repo** → pilih `freepik-checker-bot`. Railway otomatis mendeteksi config.
3. Buka tab **Variables** di service, tambahkan:
   - `TELEGRAM_BOT_TOKEN` = token dari @BotFather (wajib).
   - (opsional) `ALLOWED_USER_IDS`, `HTTP_TIMEOUT`, `LOG_LEVEL`.
4. Tab **Settings** → **Networking**: **tidak perlu** generate domain (bot ini worker, bukan web server).
5. Klik **Deploy**. Cek tab **Deployments** → **View Logs**, harus muncul:
   ```
   freepik_checker_bot.bot: Bot start. Mode: public.
   apscheduler.scheduler: Scheduler started
   telegram.ext.Application: Application started
   ```
6. Setiap push baru ke `main` akan otomatis deploy ulang. Bot tetap hidup 24/7.

> Catatan: pastikan **hanya satu instance** bot yang berjalan untuk satu token. Kalau Anda set replicas > 1, Telegram hanya mengirim setiap update ke satu instance, dan instance lain akan idle/error.

#### Opsi B — Docker (VPS / server sendiri)

```bash
docker build -t freepik-bot .
docker run -d --name freepik-bot --restart=unless-stopped \
  -e TELEGRAM_BOT_TOKEN=YOUR_TOKEN_HERE \
  freepik-bot
```

#### Opsi C — systemd di VPS Ubuntu

```ini
# /etc/systemd/system/freepik-checker-bot.service
[Unit]
Description=Freepik API Key Checker Telegram Bot
After=network.target

[Service]
Type=simple
WorkingDirectory=/home/ubuntu/freepik-checker-bot
EnvironmentFile=/home/ubuntu/freepik-checker-bot/.env
ExecStart=/home/ubuntu/freepik-checker-bot/.venv/bin/freepik-checker-bot
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now freepik-checker-bot
sudo systemctl status freepik-checker-bot
```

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
- Untuk fitur `/generate`, kredensial (email & password) **tidak disimpan** di mana pun.
  Hanya dipakai untuk satu kali sesi login via Playwright, lalu dibuang. Password message
  di Telegram otomatis dihapus oleh bot.
- Untuk pemakaian di grup, set `ALLOWED_USER_IDS` agar hanya user terpercaya yang bisa pakai.

## Lisensi

MIT.
