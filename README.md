# ClipForge AI (Local MVP)

ClipForge AI is a local MVP SaaS-style platform for turning long videos into short vertical clips with subtitles.

**Launch / LAN / VPS setup:** see [DEPLOYMENT.md](DEPLOYMENT.md). All URLs, ports,
CORS origins, limits and retention settings come from `.env` files.

## Tech Stack
- **Frontend:** Next.js (App Router, React)
- **Backend:** Python FastAPI
- **Video processing:** FFmpeg
- **Transcription:** Faster-Whisper (local model)
- **Database:** SQLite
- **Storage:** Local filesystem

## Features (MVP)
- Mandatory browser-local Sign In / Create Account gate on the cloud frontend
- Offline-safe account sessions, demo plan switching, history, and stats
- Silent Windows `ClipForgeAI-Worker` task with automatic Vercel API URL updates
- Modern dark dashboard
- Upload MP4/MOV videos (validated type/size)
- Processing progress indicator
- Automatic speech transcription via Faster-Whisper
- Real transcript-based highlight detection (heuristic scoring over transcript segments)
- Multiple short clip generation
- Automatic subtitles + word-level highlight styling (ASS): short lines, strong outline, safe-zone placement above the bottom UI, and quick clearing during speech pauses
- Vertical 9:16 conversion (blur background + foreground shifted slightly up to leave caption space)
- Clip preview and MP4 download
- Subtitle style customization
- Processing history dashboard
- Subscription design (Free/Pro limits, watermark flag) — **no real payments**

## Project Structure
```text
clipforge-ai/
  README.md
  DEPLOYMENT.md
  .gitignore
  backend/
    requirements.txt
    run.py
    .env.example
    app/
      __init__.py
      main.py
      core/
        config.py
        database.py
      models/
        __init__.py
        db_models.py
      schemas/
        __init__.py
        schemas.py
      services/
        __init__.py
        cleanup.py
        storage.py
        transcription.py
        highlights.py
        subtitles.py
        video.py
        processor.py
      api/
        __init__.py
        routes.py
    storage/
      uploads/
      processed/
      clipforge.db (created at runtime)
  frontend/
    package.json
    next.config.js
    tsconfig.json
    .env.local.example
    app/
      layout.tsx
      page.tsx
      globals.css
    components/
      Dashboard.tsx
      UploadPanel.tsx
      HistoryTable.tsx
      ClipCard.tsx
    lib/
      api.ts
      types.ts
```

## Prerequisites (Windows)
1. **Python 3.10+** (3.11/3.12 recommended)
2. **Node.js 18+** (LTS recommended)
3. **FFmpeg** installed and available on PATH
   - Check: `ffmpeg -version` and `ffprobe -version`
4. (Optional but recommended) **Git**

> No paid APIs required. Faster-Whisper runs locally; first run downloads a model.

## Beginner-Friendly Installation & Testing

### 1) Backend setup
Open PowerShell:

```powershell
cd "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

Start backend:
```powershell
python run.py
```

`run.py` reads `HOST`/`PORT` from `backend/.env` (default `127.0.0.1:8002`).
Backend will be at: `http://127.0.0.1:8002`  
API docs: `http://127.0.0.1:8002/docs`

### 2) Frontend setup
Open a **new** PowerShell window:

```powershell
cd "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai\frontend"
npm install
copy .env.local.example .env.local
npm run dev
```

Frontend will be at: `http://localhost:3000`

### 3) Test the MVP
1. Open `http://localhost:3000`.
2. Keep default user as **Free** (or switch to Pro in UI; this is local MVP design only).
3. Upload a short `.mp4` or `.mov` file (small file recommended for first test, under 100MB).
4. Watch progress bar move through queued/transcribing/analyzing/rendering.
5. After completion, preview generated clips.
6. Download an MP4 clip.
7. Change subtitle style and reprocess/upload another video to see style applied.
8. Check processing history table.

## Subscription Design (Local MVP)
- **Free:** 3 uploads, 5 clips total, watermarked exports.
- **Pro:** Rs. 2,000/month design, no watermark, HD exports, all subtitle styles.
- Limits are enforced in backend. The sidebar Free/Pro buttons remain a demo switch (no charge).
- A modular checkout flow for JazzCash, EasyPaisa, NayaPay, and cards is included but disabled until provider credentials are configured. See [PAYMENTS.md](PAYMENTS.md).

## Important Notes
- This is a **local MVP**. No auth hardening, no real payments, no cloud storage.
- Uploaded files are stored locally under `backend/storage` and served only through backend endpoints.
- Transcription/highlight detection are real local computations; quality depends on audio/model/heuristics.
- For first Faster-Whisper run, model download may take time.

## YouTube bot-check / cookies (yt-dlp)

If YouTube downloads fail with an error like:

> "Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies for the authentication."

ClipForge AI supports two **local** yt-dlp auth options via `backend/.env`:

1. **Cookies file (recommended, most reliable):**
   - Export YouTube cookies to a Netscape `cookies.txt` file (e.g. via a browser extension).
   - Set in `backend/.env`:
     ```env
     YTDLP_COOKIES_FILE=C:/Users/you/Downloads/youtube_cookies.txt
     ```
   - Restart backend.

2. **Cookies from browser (convenient, but can be locked):**
   - Set in `backend/.env`:
     ```env
     YTDLP_COOKIES_FROM_BROWSER=chrome
     ```
   - Supported formats: `chrome`, `edge`, `firefox`, `brave`, `opera`, `vivaldi`, `chromium`, or with profile/container: `chrome:Default`, `chrome:Profile 1`, `firefox:default-release`.
   - **If the browser profile is locked/open** (common on Windows), yt-dlp may fail to read cookies. Close the browser completely, or use `YTDLP_COOKIES_FILE` instead.

**Fallback behavior:** if `YTDLP_COOKIES_FILE` is set, it is used. If a download fails with a bot/auth error and `YTDLP_COOKIES_FROM_BROWSER` is set, the backend retries once using browser cookies and logs a warning. Errors returned to the UI include a clear hint to configure cookies.

**Test:**
```powershell
# in backend/.env set YTDLP_COOKIES_FILE or YTDLP_COOKIES_FROM_BROWSER, restart backend, then:
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8002/api/videos/youtube" `
  -ContentType "application/json" `
  -Body '{"youtube_url":"https://www.youtube.com/watch?v=VIDEO_ID","subtitle_style":"bold_yellow","subtitle_language":"en"}'
```

## Troubleshooting
- **FFmpeg not found:** install FFmpeg and ensure `ffmpeg`/`ffprobe` are on PATH.
- **Slow processing:** use a short video and smaller Whisper model (`WHISPER_MODEL=tiny` in backend `.env`).
- **CORS/API errors:** check `HOST`/`PORT`/`CORS_ORIGINS` in backend `.env` and `NEXT_PUBLIC_API_URL` in frontend `.env.local` (defaults: `127.0.0.1:8002` and `http://127.0.0.1:8002`). For LAN/mobile use `HOST=0.0.0.0` and see [DEPLOYMENT.md](DEPLOYMENT.md).
- **HTTP 503 "Storage is full":** lower `RETENTION_KEEP_DAYS`/`RETENTION_KEEP_RECENT` or delete old videos; cleanup runs automatically.
- **HTTP 429 "Server busy":** wait for the current jobs or raise `MAX_CONCURRENT_JOBS`.
- **YouTube bot check:** set `YTDLP_COOKIES_FILE` or `YTDLP_COOKIES_FROM_BROWSER` in `backend/.env` and restart backend.
- **`open() got an unexpected keyword argument 'metadata_errors'`:** `faster-whisper` 1.x requires PyAV <=13.x; `requirements.txt` pins `av==13.1.0`. Reinstall: `pip install -r requirements.txt`.
- **`FFmpeg error:` with blank/empty message on Free-plan clips:** the watermark `drawtext` filter tried to use fontconfig and crashed with `Fontconfig error: Cannot load default config file: File not found`. The renderer now passes an explicit `fontfile` (Windows Arial, or `CLIPFORGE_WATERMARK_FONT`), and reports exit codes when FFmpeg emits no stderr.
- **Job stuck at `transcribing`/`rendering` forever:** this happens if the backend process exits mid-job (FastAPI background tasks are in-memory). On startup ClipForge AI now detects non-terminal jobs, re-queues them, reuses any completed download, and resumes processing. Startup logs include `Recovering N interrupted job(s)`.
- **Module errors:** re-activate venv and reinstall `requirements.txt`.
