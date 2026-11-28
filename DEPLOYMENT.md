# ClipForge AI — Startup & Deployment Guide

All hostnames, ports, CORS origins, limits and retention rules are configured with
environment variables. No source-code edits are needed to move between local, LAN
and VPS use.

## 1. Configuration files

| File | Purpose |
| --- | --- |
| `backend/.env` | Backend settings (copy from `backend/.env.example`) |
| `frontend/.env.local` | Frontend API URL (copy from `frontend/.env.local.example`) |

### Backend variables

| Variable | Default | Notes |
| --- | --- | --- |
| `ENV` | `development` | `production` disables the localhost CORS regex |
| `HOST` | `127.0.0.1` | Set `0.0.0.0` for LAN/mobile or VPS |
| `PORT` | `8002` | Backend API port |
| `DATABASE_URL` | `sqlite:///./storage/clipforge.db` | SQLite database |
| `STORAGE_DIR` / `UPLOAD_DIR` / `PROCESSED_DIR` | `./storage/...` | File storage; relative paths resolve against `backend/` |
| `MAX_UPLOAD_MB` | `500` | Rejects larger uploads while streaming |
| `MAX_VIDEO_SECONDS` | `3600` | Rejects longer videos after ffprobe |
| `YOUTUBE_MAX_FILE_MB` | `500` | yt-dlp hard download cap |
| `MAX_CONCURRENT_JOBS` | `2` | Extra jobs get HTTP 429 |
| `CORS_ORIGINS` | localhost:3000/3001 | Comma-separated frontend origins; add LAN/VPS origin |
| `CORS_ORIGIN_REGEX` | localhost any port (dev only) | Optional override; empty disables |
| `RETENTION_ENABLED` | `true` | Enables cleanup + disk budget |
| `RETENTION_KEEP_RECENT` | `10` | Always keep this many newest completed jobs |
| `RETENTION_KEEP_DAYS` | `14` | Delete older completed jobs |
| `RETENTION_FAILED_DAYS` | `2` | Delete older failed jobs |
| `RETENTION_MIN_FREE_GB` | `3` | Disk headroom; triggers cleanup then HTTP 503 |
| `TEMP_MAX_AGE_HOURS` | `24` | Remove old `.part`/`.ytdl`/zero-byte files |
| `WHISPER_MODEL` | `small` | `tiny`/`base` are faster on CPU |

### Frontend variables

| Variable | Notes |
| --- | --- |
| `NEXT_PUBLIC_API_URL` | Backend base URL. If unset, the frontend calls the backend on the same hostname it was opened from |
| `NEXT_PUBLIC_API_PORT` | Port used by the same-host fallback (default `8002`) |

> Because `NEXT_PUBLIC_*` values are baked in at build time, rebuild the frontend
> after changing them.

## 2. Local development (Windows PowerShell)

```powershell
cd "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python run.py
```

Backend: `http://127.0.0.1:8002` — API docs: `http://127.0.0.1:8002/docs`

```powershell
# new terminal
cd "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai\frontend"
npm install
copy .env.local.example .env.local
npm run dev
```

Frontend: `http://localhost:3000`

Prerequisites: Python 3.10+, Node 18+, `ffmpeg` and `ffprobe` on PATH. The first
Whisper run downloads a local model; no paid APIs are used.

## 3. LAN / mobile access

1. Find the host machine's LAN IP (e.g. `192.168.1.50`).
2. `backend/.env`:
   ```env
   HOST=0.0.0.0
   PORT=8002
   CORS_ORIGINS=http://localhost:3000,http://192.168.1.50:3000
   ```
3. `frontend/.env.local`:
   ```env
   NEXT_PUBLIC_API_URL=http://192.168.1.50:8002
   ```
   Or leave `NEXT_PUBLIC_API_URL` blank: the app will use the hostname in the
   browser address bar with `NEXT_PUBLIC_API_PORT`, which works from a phone.
4. Start the frontend bound to all interfaces: `npm run dev -- -H 0.0.0.0`.
5. Allow ports `8002` and `3000` through Windows Firewall, then open
   `http://192.168.1.50:3000` on the phone.

`HOST=0.0.0.0` is required — binding to `127.0.0.1` only accepts local traffic.

## 4. Cloud / VPS deployment (Linux)

Example: Ubuntu 22.04+, Python 3.11, Node 20, FFmpeg from apt.

```bash
sudo apt update && sudo apt install -y python3-venv python3-pip ffmpeg nodejs npm nginx
git clone <your-repo> /srv/clipforge-ai
cd /srv/clipforge-ai/backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` for production:

```env
ENV=production
HOST=127.0.0.1
PORT=8002
CORS_ORIGINS=https://clips.example.com
RETENTION_MIN_FREE_GB=5
```

Keep `HOST=127.0.0.1` and let nginx terminate public traffic. Set
`CORS_ORIGIN_REGEX=` (empty) so only the explicit `CORS_ORIGINS` are accepted.

### systemd service

`/etc/systemd/system/clipforge.service`:

```ini
[Unit]
Description=ClipForge AI Backend
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/srv/clipforge-ai/backend
EnvironmentFile=/srv/clipforge-ai/backend/.env
ExecStart=/srv/clipforge-ai/backend/.venv/bin/python run.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now clipforge
sudo journalctl -u clipforge -f
```

### Frontend build

```bash
cd /srv/clipforge-ai/frontend
npm install
printf 'NEXT_PUBLIC_API_URL=https://clips.example.com\n' > .env.local
npm run build
```

`next.config.js` uses `output: "standalone"`, so deploy
`frontend/.next/standalone` plus `frontend/.next/static` and `frontend/public`.
A simple systemd unit can run `node frontend/.next/standalone/server.js` with
`PORT=3000` and `HOSTNAME=127.0.0.1`.

### nginx reverse proxy (excerpt)

```nginx
server {
    listen 80;
    server_name clips.example.com;

    location /api/ { proxy_pass http://127.0.0.1:8002; proxy_http_version 1.1; }
    location / { proxy_pass http://127.0.0.1:3000; }
    client_max_body_size 500m;
}
```

Add TLS with certbot. Set `NEXT_PUBLIC_API_URL=https://clips.example.com` before
building so browser requests use the public domain.

## 5. Cleanup, retention and guards

- **Partial files:** stale `.part`/`.ytdl`/`.tmp` files older than
  `TEMP_MAX_AGE_HOURS` are deleted at startup and after every job.
- **Old jobs:** completed jobs older than `RETENTION_KEEP_DAYS` and failed jobs
  older than `RETENTION_FAILED_DAYS` are removed, except the newest
  `RETENTION_KEEP_RECENT` completed jobs. Deleting a video in the UI removes its
  files immediately.
- **Low disk:** when free space drops below `RETENTION_MIN_FREE_GB`, cleanup runs
  automatically. If space is still low, new uploads get HTTP 503 and rendering
  fails with a clear message instead of filling the disk.
- **Bad inputs:** only MP4/MOV within `MAX_UPLOAD_MB` are accepted, files are
  streamed with a hard cap, videos longer than `MAX_VIDEO_SECONDS` are rejected,
  YouTube downloads are capped by `YOUTUBE_MAX_FILE_MB`.
- **Overload:** more than `MAX_CONCURRENT_JOBS` active jobs return HTTP 429.
- **Crashes:** jobs left non-terminal by a restart are re-queued at startup;
  interrupted runs reuse an existing completed download.

Set `RETENTION_ENABLED=false` to disable automatic deletion entirely (you must
then manage disk space yourself).

## 6. Verify the build

```powershell
# backend (from backend/)
.\.venv\Scripts\python.exe -m compileall -q app run.py
.\.venv\Scripts\python.exe -c "from app.main import app; print('backend import ok')"

# frontend (from frontend/)
npm run build
```

Health check: `curl http://127.0.0.1:8002/api/health` →
`{"status":"ok","app":"ClipForge AI"}`.

## 7. Troubleshooting

- **CORS error from another device:** add that device's origin to `CORS_ORIGINS`
  and restart the backend; confirm `ENV` is not `production` if you rely on the
  localhost regex.
- **`Cannot reach backend`:** check `HOST`/`PORT` in `backend/.env`, the frontend
  `NEXT_PUBLIC_API_URL`, and firewall rules. For LAN use `0.0.0.0`.
- **Disk full quickly:** lower `RETENTION_KEEP_DAYS`/`RETENTION_KEEP_RECENT`, or
  reduce `MAX_UPLOAD_MB`/`YOUTUBE_MAX_FILE_MB`.
- **YouTube bot check:** set `YTDLP_COOKIES_FILE` or
  `YTDLP_COOKIES_FROM_BROWSER` and restart.
- **Stuck job after restart:** startup recovery logs
  `Recovering N interrupted job(s)` and resumes it.
