# ClipForge AI — 100% Free 24/7 Cloud Deployment

> **Update 2026-11-30:** Read `CLOUD_STATUS.md` first. The frontend is live on Vercel, but
> Hugging Face and Render now block free Docker/compute creation on this account/current
> policy. This guide is kept for the exact commands to use once a free backend host is
> available (HF free eligibility for `NOT4LI` starts 2026-12-28).
>
> The current free setup uses the hidden Windows task `ClipForgeAI-Worker` for the
> backend/tunnel and Vercel for the standalone cloud frontend. Run `INSTALL_WORKER.ps1`
> once after logon; it publishes the tunnel URL to Vercel automatically.

This guide deploys ClipForge AI with **zero credit card** and **zero paid tiers**:

| Layer | Platform | What it hosts | Cost |
| --- | --- | --- | --- |
| Backend API + FFmpeg + Whisper | Hugging Face Space (Docker) | FastAPI on port 7860 | Free |
| Frontend | Vercel | Next.js static/SSR site | Free |
| Indexing | Google Search Console | Your Vercel URL | Free |

Both platforms have free tiers that stay online 24/7 for public projects. HF Spaces may **sleep after inactivity** on free CPU hardware; the first request wakes it (allow ~30–60 s).

---

## Step 0 — Prerequisites (one time, on your PC)

You already have Git installed. If moving to another machine:

1. Install Git: https://git-scm.com/download/win
2. Create accounts (both free, no card):
   - GitHub: https://github.com/signup
   - Hugging Face: https://huggingface.co/join
   - Vercel: https://vercel.com/signup (use "Continue with GitHub")
   - Google Search Console: https://search.google.com/search-console (use your Google account)

Set your Git identity (run once):

```powershell
git config --global user.name "YOUR_GITHUB_USERNAME"
git config --global user.email "you@example.com"
```

---

## Step 1 — Push the code to GitHub

Run these in PowerShell from the project folder. Replace `YOUR_USERNAME` with your GitHub username.

```powershell
cd "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai"

# Initialize a clean repo (only if not already a repo)
git init

# Stage everything except ignored files (.env, node_modules, .venv, videos)
git add .

# Confirm no secrets or heavy files are staged
git status --short

# First commit
git commit -m "ClipForge AI: cloud-ready backend, frontend, and checkout scaffolding"

# Create the GitHub repo (requires GitHub CLI: winget install GitHub.CLI)
gh auth login
gh repo create clipforge-ai --public --source=. --remote=origin --push
```

If you prefer not to install GitHub CLI:

1. Go to https://github.com/new
2. Name: `clipforge-ai`, choose **Public**, do **not** add a README/license (we already have files).
3. Click **Create repository**, then copy the HTTPS URL and run:

```powershell
git remote add origin https://github.com/YOUR_USERNAME/clipforge-ai.git
git branch -M main
git push -u origin main
```

> **Security check:** `.env`, `.env.local`, `.venv`, `node_modules`, and `*.mp4` are ignored. If `git status` lists any of them, stop and fix `.gitignore` before committing.

---

## Step 2 — Create the free Hugging Face Space (Docker)

1. Go to https://huggingface.co/new-space
2. Fill in:
   - **Owner:** your username
   - **Space name:** `clipforge-ai` (this becomes `https://YOUR_USERNAME-clipforge-ai.hf.space`)
   - **License:** MIT (or any)
   - **Visibility:** Public
   - **Space SDK:** **Docker**
   - **Docker template:** Blank
3. Click **Create Space**.

### Connect the backend code

The Space builds from the `backend/` folder. We included a `backend/README.md` with Hugging Face front-matter so the folder can be used directly.

**Option A — sync just the backend folder (recommended):**

```powershell
cd "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai"
git clone https://huggingface.co/spaces/YOUR_USERNAME/clipforge-ai hf-space-clone
Copy-Item backend\Dockerfile hf-space-clone\
Copy-Item backend\.dockerignore hf-space-clone\
Copy-Item backend\README.md hf-space-clone\
Copy-Item backend\requirements.txt hf-space-clone\
Copy-Item backend\app hf-space-clone\app -Recurse -Force
Copy-Item backend\run.py hf-space-clone\ -ErrorAction SilentlyContinue
cd hf-space-clone
git add .
git commit -m "ClipForge AI backend for HF Spaces"
git push
```

**Option B — add the HF Space as a second Git remote from the same repo:**

Hugging Face cannot use a subfolder as build context when pushing from the monorepo, so Option A (a clean `hf-space-clone` folder) is the reliable choice.

### Space secrets (no credit card, but keep secrets private)

In your Space → **Settings → Variables and secrets → New secret**, add only if you need them:

| Name | Value | Needed? |
| --- | --- | --- |
| `CORS_ORIGINS` | `https://YOUR_PROJECT.vercel.app` | Recommended after Vercel deploy |
| `ENV` | `production` | Already set in Dockerfile |
| `YTDLP_COOKIES_FROM_BROWSER` | leave empty in cloud | Optional |
| Payment secrets | see `PAYMENTS.md` | Only for real payments |

The Dockerfile already sets `ENV=production`, `HOST=0.0.0.0`, `PORT=7860`, writable `/app/data/storage`, `/tmp/clipforge`, and `HF_HOME=/app/data/hf-cache`. It installs FFmpeg and all `requirements.txt` packages, and runs as UID 1000 so uploads and SQLite never hit permission errors.

Wait for the Space log to show `Uvicorn running on http://0.0.0.0:7860`. Test:

```text
https://YOUR_USERNAME-clipforge-ai.hf.space/api/health
```

Expected: `{"status":"ok","app":"ClipForge AI"}`

---

## Step 3 — Import the frontend into Vercel (free)

1. Go to https://vercel.com/new and click **Import** on your GitHub `clipforge-ai` repo.
2. Vercel auto-detects Next.js. Set:
   - **Root Directory:** `frontend` (click **Edit** next to Root Directory)
   - **Framework Preset:** Next.js
   - **Build Command:** `npm run build` (default)
   - **Output Directory:** leave default (`.next`)
   - **Install Command:** `npm install` (default)
3. Expand **Environment Variables** and add:

| Name | Value |
| --- | --- |
| `NEXT_PUBLIC_API_URL` | `https://YOUR_USERNAME-clipforge-ai.hf.space` |
| `NEXT_PUBLIC_SITE_URL` | `https://YOUR_PROJECT.vercel.app` (set after first deploy, then redeploy) |
| `NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION` | optional verification code from Search Console |

4. Click **Deploy**. First build takes ~1–2 minutes.
5. After deploy, copy the permanent URL (e.g. `https://clipforge-ai.vercel.app` or `https://clipforge-ai-YOUR_USERNAME.vercel.app`).
6. Go to Project Settings → Environment Variables → edit `NEXT_PUBLIC_SITE_URL` to that URL → **Redeploy** so canonical/sitemap URLs are correct.

> `frontend/next.config.js` automatically disables standalone output on Vercel and keeps it for local standalone hosting, so the same repo works in both places.

---

## Step 4 — Submit the Vercel URL to Google Search Console

1. Open https://search.google.com/search-console
2. Click **Add property**:
   - Choose **Domain** and enter `YOUR_PROJECT.vercel.app` (recommended), or **URL prefix** with your full `https://...` URL.
3. Verify ownership. Easiest: choose **HTML tag**, copy the content value (just the code, not the full tag).
   - Add it as `NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION` in Vercel env vars and redeploy, **or** add it in Vercel → Project Settings → **Verification** if available.
   - Click **Verify** in Search Console.
4. Submit the sitemap:
   - In the left menu, click **Sitemaps**.
   - Enter `sitemap.xml` and click **Submit**.
   - Status should become **Success** within a few minutes.
5. (Optional but faster) Request indexing:
   - In **URL Inspection**, paste your homepage URL.
   - Click **Request indexing**.

Google typically takes a few days to weeks to show the site in search results. The included `robots.ts`, `sitemap.ts`, metadata, OpenGraph tags, and canonical URL make it indexable.

---

## Useful checks after deployment

```powershell
# Backend health
Invoke-RestMethod https://YOUR_USERNAME-clipforge-ai.hf.space/api/health

# Frontend home page
(Invoke-WebRequest https://YOUR_PROJECT.vercel.app -UseBasicParsing).StatusCode

# robots.txt and sitemap.xml
(Invoke-WebRequest https://YOUR_PROJECT.vercel.app/robots.txt -UseBasicParsing).Content
(Invoke-WebRequest https://YOUR_PROJECT.vercel.app/sitemap.xml -UseBasicParsing).Content
```

---

## Important limitations of the free tier (be aware)

- **HF free CPU Space sleeps** after inactivity; first request wakes it. Upgrade is optional and requires payment — not needed for this free setup.
- **Whisper model download** (~150 MB for `base`) happens on first transcription and is cached in `/app/data/hf-cache`. HF free Spaces have an ephemeral filesystem that resets on restart, so it may re-download after a cold restart. That is expected and free.
- **Storage is ephemeral**: uploaded videos and rendered clips are cleared on Space restart. Built-in retention cleanup also runs on startup.
- **Concurrent jobs** are limited to 1 on the free tier (`MAX_CONCURRENT_JOBS=1` in the Dockerfile), which prevents overload.
- **YouTube downloads** may be rate-limited by YouTube; configure cookies only if needed, and never commit cookie files.
- **No auth hardening**: this is an MVP. Do not put sensitive data in the public Space.
