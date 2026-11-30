# ClipForge AI — Cloud Status (2026-11-30)

## What is live right now (100% free)

| Layer | Status | URL |
| --- | --- | --- |
| Frontend (Vercel) | **LIVE production** | https://clipforge-ai-flame.vercel.app |
| Alternate Vercel URL | LIVE | https://clipforge-ai-ali-7ac3.vercel.app |
| Latest deployment | READY | `dpl_TBvt9EU71FTbACme3njFoxCrPyJv` |
| `robots.txt` | HTTP 200 | https://clipforge-ai-flame.vercel.app/robots.txt |
| `sitemap.xml` | HTTP 200 | https://clipforge-ai-flame.vercel.app/sitemap.xml |
| Canonical URL | Correct | `https://clipforge-ai-flame.vercel.app` |
| GitHub repo | Pushed, clean | https://github.com/freefire62734-cmd/clipforge-ai |

Verified production environment variables:
- `NEXT_PUBLIC_API_URL` = the **current temporary backend tunnel** (see `LIVE_URLS.txt`).
  The frontend is redeployed whenever that tunnel changes; a tunnel restart breaks the
  old URL, so re-run the Vercel env update below after each `START_PUBLIC.ps1` run.
- `NEXT_PUBLIC_SITE_URL` = `https://clipforge-ai-flame.vercel.app`.

## Backend: permanent 24/7 free hosting is currently blocked

The backend container needs FFmpeg + yt-dlp + Faster-Whisper. Every free no-card Docker host
was checked on 2026-11-30:

| Host | Result |
| --- | --- |
| Hugging Face Docker Space | `402 Payment Required`: *"Static Spaces are free for everyone, but hosting Gradio and Docker Spaces on free cpu-basic requires a PRO subscription."* |
| Hugging Face ZeroGPU (free) | Account must be at least **30 days old**. `NOT4LI` was created `2026-11-28T11:45:19Z`, so free eligibility starts **2026-12-28T11:45:19Z**. |
| Render free Docker | `402 Payment information is required to complete this request.` |
| Koyeb | Now paid-only after joining Mistral AI. |
| Cloudflare Containers | Requires the $5/mo Workers Paid plan. |
| Fly.io | Requires a card; the no-card credit is only $1 (one-time). |

Therefore there is **no permanent free backend URL yet**. The local tunnel URLs from
`START_PUBLIC.ps1` are free but temporary and only work while this PC is online.

---

## Exact commands to create the Hugging Face backend when eligible

Eligible means either the account reaches 30 days old, or PRO is activated. Run in PowerShell:

```powershell
$root = "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai"
cd $root

# 1. Make sure you are logged in as NOT4LI
hf auth login
hf auth whoami

# 2. Create the public Docker Space (port 7860 is already set in backend/Dockerfile)
hf repos create NOT4LI/clipforge-ai --type space --sdk docker --public --exist-ok

# 3. Sync only the backend folder into a clean clone
$space = Join-Path $env:TEMP "clipforge-hf-space"
git clone https://huggingface.co/spaces/NOT4LI/clipforge-ai $space
Copy-Item backend\Dockerfile $space\
Copy-Item backend\.dockerignore $space\
Copy-Item backend\README.md $space\
Copy-Item backend\requirements.txt $space\
Copy-Item backend\app $space\app -Recurse -Force
Copy-Item backend\run.py $space\ -ErrorAction SilentlyContinue

cd $space
git add .
git commit -m "ClipForge AI backend for HF Spaces"
git push
```

Expected backend URL:

```text
https://NOT4LI-clipforge-ai.hf.space/api/health
```

Expected response:

```json
{"status":"ok","app":"ClipForge AI"}
```

Then point Vercel at it and redeploy:

```powershell
$env:VERCEL_TOKEN = "<paste a Vercel token from https://vercel.com/account/tokens>"
cd "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai\frontend"

echo "https://NOT4LI-clipforge-ai.hf.space" | vercel env add NEXT_PUBLIC_API_URL production --token $env:VERCEL_TOKEN
vercel --prod --yes --token $env:VERCEL_TOKEN
```

> If `NEXT_PUBLIC_API_URL` already exists, remove it first:
> `vercel env rm NEXT_PUBLIC_API_URL production --confirm-name NEXT_PUBLIC_API_URL --token $env:VERCEL_TOKEN`

---

## Exact commands for Render (only if a card is added)

```powershell
$env:Path = [Environment]::GetEnvironmentVariable('Path','User') + ';' + [Environment]::GetEnvironmentVariable('Path','Machine')
render login
render workspace set tea-dc60su95efls73a44ao0

render services create `
  --name clipforge-ai `
  --type web_service `
  --repo https://github.com/freefire62734-cmd/clipforge-ai `
  --branch main `
  --runtime docker `
  --root-directory backend `
  --plan free `
  --region oregon `
  --health-check-path /api/health `
  --env-var 'ENV=production' `
  --env-var 'WHISPER_MODEL=tiny' `
  --env-var 'MAX_CONCURRENT_JOBS=1' `
  --confirm
```

---

## Local free tunnel (temporary, while this PC is online)

Run:

```powershell
powershell -ExecutionPolicy Bypass -File "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai\START_PUBLIC.ps1"
```

Fresh URLs are written to `LIVE_URLS.txt`. Cloudflared quick tunnels are used first;
LocalTunnel is the fallback. These URLs change on every restart. The backend allows
`*.loca.lt`, `*.trycloudflare.com`, `*.app.lhr.life`, `*.hf.space`, and `*.vercel.app`
origins in CORS.

After each restart, point the permanent frontend at the new backend URL and redeploy
(replace `<BACKEND_URL>` with the `Backend:` line from `LIVE_URLS.txt`):

```powershell
$tok = "<your Vercel token>"
cd "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai\frontend"
vercel env rm NEXT_PUBLIC_API_URL production --confirm-name NEXT_PUBLIC_API_URL --token $tok
"<BACKEND_URL>" | vercel env add NEXT_PUBLIC_API_URL production --token $tok
vercel --prod --yes --token $tok
```

---

## Google Search Console — status

Completed on 2026-11-30 for the account `freefire62734@gmail.com`:

1. URL-prefix property added: `https://clipforge-ai-flame.vercel.app`.
2. Verification method: **HTML tag**. Live homepage contains:
   `<meta name="google-site-verification" content="pkAugfHKI_KBMWTrfAHFsFb22BUQ4Jbck9JF9tPE9Ps" />`
   The value is also set in Vercel Production as `NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION`.
3. Search Console shows **Ownership verified**.
4. Sitemap submitted: `sitemap.xml` → **Success**, 1 discovered page, 0 videos.
5. URL Inspection was run for the homepage and **Request indexing** was clicked. Google
   replied: *"Quota Exceeded — try submitting this again tomorrow."* The sitemap is already
   submitted, so Google will still discover the site from it during normal crawling.

To retry manual indexing tomorrow:

1. Open https://search.google.com/search-console
2. Select `https://clipforge-ai-flame.vercel.app`
3. **URL inspection** → paste `https://clipforge-ai-flame.vercel.app/` → **Request indexing**.
