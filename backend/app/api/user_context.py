from __future__ import annotations

import re
from fastapi import Request
from sqlalchemy.orm import Session

from ..models.db_models import User, uid

DEFAULT_EMAIL = "local@clipforge.ai"
_ID_RE = re.compile(r"^[0-9a-f]{32}$", re.IGNORECASE)


def get_or_create_default_user(db: Session) -> User:
    """Internal fallback for legacy requests that do not carry an account header."""
    user = db.query(User).filter(User.email == DEFAULT_EMAIL).first()
    if not user:
        user = User(email=DEFAULT_EMAIL, name="Local User", plan="free")
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def resolve_user(request: Request, db: Session) -> User:
    """Resolve the browser account sent by the cloud frontend.

    The frontend stores its session locally and sends the account id on every
    worker request. Unknown/missing headers fall back to the legacy local user
    so old API clients keep working.
    """
    user_id = (request.headers.get("x-clipforge-user-id") or "").strip().lower()
    if _ID_RE.fullmatch(user_id):
        user = db.get(User, user_id)
        if user:
            return user

    email = (request.headers.get("x-clipforge-email") or "").strip().lower()
    if email and len(email) <= 255:
        user = db.query(User).filter(User.email == email).first()
        if user:
            return user

    return get_or_create_default_user(db)
