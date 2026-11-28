---
title: ClipForge AI API
emoji: 🎬
colorFrom: indigo
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# ClipForge AI backend

FastAPI service for upload/YouTube input, Faster-Whisper transcription, highlight detection, and FFmpeg 9:16 rendering.

- Health check: `/api/health`
- Docs: `/docs`
- Port: `7860`
- Storage: `/app/data/storage` (owned by UID 1000)
- Whisper cache: `/app/data/hf-cache`

All runtime settings come from environment variables. See `.env.example`. For Hugging Face Spaces, set the frontend origin in `CORS_ORIGINS` to the real Vercel URL and restart the Space.
