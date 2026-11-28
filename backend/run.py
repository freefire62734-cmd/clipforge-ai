"""Env-driven backend entrypoint.

Host/port come from backend/.env (HOST, PORT). Set HOST=0.0.0.0 for LAN/mobile
or cloud/VPS access. RELOAD=1 enables uvicorn auto-reload for development only.
"""
from __future__ import annotations

import os
import uvicorn

from app.core.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=os.getenv("RELOAD", "0").lower() in {"1", "true", "yes", "on"},
        log_level="info",
    )
