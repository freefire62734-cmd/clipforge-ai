from __future__ import annotations

import re
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models.db_models import User, uid
from ..schemas.schemas import (
    AuthSignInRequest,
    AuthSignUpRequest,
    AuthSyncRequest,
    UserOut,
)

router = APIRouter()

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_HASH_RE = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
_ID_RE = re.compile(r"^[0-9a-f]{32}$", re.IGNORECASE)


def _clean_email(value: str) -> str:
    return (value or "").strip().lower()


def _validate(payload: AuthSignUpRequest | AuthSignInRequest | AuthSyncRequest) -> str:
    email = _clean_email(payload.email)
    if not _EMAIL_RE.fullmatch(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    if not _HASH_RE.fullmatch(payload.password_hash or ""):
        raise HTTPException(status_code=400, detail="Invalid password verifier.")
    return email


def _normalize_plan(value: str | None) -> str:
    return "pro" if (value or "").strip().lower() == "pro" else "free"


def _pick_id(client_id: str | None, db: Session) -> str:
    candidate = (client_id or "").strip().lower()
    if _ID_RE.fullmatch(candidate) and db.get(User, candidate) is None:
        return candidate
    new_id = uid()
    while db.get(User, new_id) is not None:
        new_id = uid()
    return new_id


@router.post("/auth/signup", response_model=UserOut)
def signup(payload: AuthSignUpRequest, db: Session = Depends(get_db)):
    email = _validate(payload)
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        if existing.password_hash and secrets.compare_digest(
            existing.password_hash.lower(), payload.password_hash.lower()
        ):
            return existing
        raise HTTPException(status_code=409, detail="An account with that email already exists. Sign in instead.")

    user = User(
        id=_pick_id(payload.client_id, db),
        email=email,
        name=(payload.name or email.split("@")[0]).strip()[:120],
        plan=_normalize_plan(payload.plan),
        password_hash=payload.password_hash.lower(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/auth/signin", response_model=UserOut)
def signin(payload: AuthSignInRequest, db: Session = Depends(get_db)):
    email = _validate(payload)
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.password_hash:
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    if not secrets.compare_digest(user.password_hash.lower(), payload.password_hash.lower()):
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    return user


@router.post("/auth/sync", response_model=UserOut)
def sync_account(payload: AuthSyncRequest, db: Session = Depends(get_db)):
    """Best-effort sync of a browser-local account when the worker is reachable."""
    email = _validate(payload)
    user = db.query(User).filter(User.email == email).first()
    if user:
        if user.password_hash and not secrets.compare_digest(
            user.password_hash.lower(), payload.password_hash.lower()
        ):
            raise HTTPException(status_code=409, detail="This email is already registered on the worker.")
        user.password_hash = payload.password_hash.lower()
        user.name = (payload.name or user.name).strip()[:120]
        user.plan = _normalize_plan(payload.plan)
    else:
        user = User(
            id=_pick_id(payload.client_id, db),
            email=email,
            name=(payload.name or email.split("@")[0]).strip()[:120],
            plan=_normalize_plan(payload.plan),
            password_hash=payload.password_hash.lower(),
        )
        db.add(user)
    db.commit()
    db.refresh(user)
    return user
