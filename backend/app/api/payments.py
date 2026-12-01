from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from ..core.config import settings
from ..core.database import get_db
from ..models.db_models import PaymentOrder, User, uid
from ..schemas.schemas import (
    AdminApproveOut,
    AdminPaymentOrderOut,
    CheckoutOut,
    CheckoutRequest,
    ManualPaymentRequest,
    ManualPaymentSyncRequest,
    PaymentConfigOut,
    PaymentOrderOut,
    PaymentProviderOut,
    PaymentWebhookOut,
)
from ..services.payments import (
    PaymentProviderNotConfigured,
    WebhookVerificationError,
    get_provider,
    list_provider_info,
)
from .user_context import resolve_user

logger = logging.getLogger(__name__)
router = APIRouter()


class AdminAuthRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)


def _require_admin(request: Request) -> None:
    expected = (settings.admin_password or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="ADMIN_PASSWORD is not configured on the backend.")
    provided = (request.headers.get("X-Admin-Password") or "").strip()
    if provided != expected:
        raise HTTPException(status_code=401, detail="Invalid admin password.")


def _payment_order_out(order: PaymentOrder) -> PaymentOrderOut:
    return PaymentOrderOut.model_validate(order)


def _admin_order_out(order: PaymentOrder) -> AdminPaymentOrderOut:
    return AdminPaymentOrderOut(
        id=order.id,
        provider=order.provider,
        amount=order.amount,
        currency=order.currency,
        status=order.status,
        sender_number=order.sender_number,
        transaction_id=order.transaction_id,
        review_note=order.review_note,
        created_at=order.created_at,
        updated_at=order.updated_at,
        reviewed_at=order.reviewed_at,
        paid_at=order.paid_at,
        user_email=order.user.email if order.user else "",
        user_name=order.user.name if order.user else "",
        user_plan=order.user.plan if order.user else "free",
    )


@router.get("/payments/providers", response_model=list[PaymentProviderOut])
def payment_providers():
    providers = list_provider_info()
    return [
        PaymentProviderOut(
            id=p.id,
            label=p.label,
            enabled=p.enabled,
            detail=p.detail,
            manual_available=getattr(p, "manual_available", True),
            checkout_available=getattr(p, "checkout_available", p.enabled),
        )
        for p in providers
    ]


@router.get("/payments/config", response_model=PaymentConfigOut)
def payment_config():
    return PaymentConfigOut(
        jazzcash_number=settings.jazzcash_number,
        jazzcash_iban=settings.jazzcash_iban,
        account_title=settings.account_title,
        card_checkout_url=settings.card_checkout_url,
        amount=settings.pro_monthly_price_inr,
        currency="PKR",
    )


@router.post("/payments/checkout", response_model=CheckoutOut)
def create_checkout(payload: CheckoutRequest, request: Request, db: Session = Depends(get_db)):
    try:
        provider = get_provider(payload.provider)
    except PaymentProviderNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = resolve_user(request, db)
    order = PaymentOrder(
        id=uid(),
        user_id=user.id,
        provider=provider.id,
        amount=settings.pro_monthly_price_inr,
        currency="PKR",
        status="pending",
        request_payload={"provider": provider.id},
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    try:
        result = provider.create_checkout(
            order_id=order.id,
            amount=order.amount,
            currency=order.currency,
        )
        checkout_url = result.checkout_url
        instructions = result.instructions
    except PaymentProviderNotConfigured:
        checkout_url = None
        instructions = (
            "Gateway checkout is not configured. Transfer to the JazzCash account shown and submit your "
            "sender account and Transaction ID for manual verification."
        )

    order.checkout_url = checkout_url
    order.provider_ref = order.provider_ref or order.id
    order.response_payload = {"instructions": instructions}
    order.updated_at = datetime.utcnow()
    db.add(order)
    db.commit()
    db.refresh(order)

    return CheckoutOut(
        order_id=order.id,
        provider=order.provider,
        amount=order.amount,
        currency=order.currency,
        status=order.status,
        checkout_url=order.checkout_url,
        instructions=instructions,
        manual_available=True,
    )


@router.post("/payments/orders/{order_id}/submit", response_model=PaymentOrderOut)
def submit_manual_payment(
    order_id: str,
    payload: ManualPaymentRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = resolve_user(request, db)
    order = db.get(PaymentOrder, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    if order.status == "paid":
        return _payment_order_out(order)

    order.sender_number = payload.sender_number.strip()
    order.transaction_id = payload.transaction_id.strip()
    order.review_note = payload.note.strip() or None
    order.status = "pending"
    order.updated_at = datetime.utcnow()
    db.add(order)
    db.commit()
    db.refresh(order)
    return _payment_order_out(order)


@router.post("/payments/manual-sync", response_model=PaymentOrderOut)
def sync_manual_payment(payload: ManualPaymentSyncRequest, request: Request, db: Session = Depends(get_db)):
    """Create-or-update a manual payment submission. Used by cloud offline queue sync."""
    try:
        provider = get_provider(payload.provider)
    except PaymentProviderNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = resolve_user(request, db)
    order = db.get(PaymentOrder, payload.order_id) if payload.order_id else None
    if order and order.user_id != user.id:
        order = None
    if not order:
        order = PaymentOrder(
            id=(payload.order_id or uid())[:32],
            user_id=user.id,
            provider=provider.id,
            amount=int(payload.amount or settings.pro_monthly_price_inr),
            currency=(payload.currency or "PKR").upper(),
            status="pending",
            request_payload={"provider": provider.id, "manual_sync": True},
        )
        db.add(order)

    if order.status != "paid":
        order.sender_number = payload.sender_number.strip()
        order.transaction_id = payload.transaction_id.strip()
        order.review_note = payload.note.strip() or None
        order.status = "pending"
        order.provider = provider.id
        order.amount = int(payload.amount or order.amount or settings.pro_monthly_price_inr)
        order.currency = (payload.currency or order.currency or "PKR").upper()
    order.updated_at = datetime.utcnow()
    db.add(order)
    db.commit()
    db.refresh(order)
    return _payment_order_out(order)


@router.get("/payments/orders/{order_id}", response_model=PaymentOrderOut)
def payment_order(order_id: str, request: Request, db: Session = Depends(get_db)):
    user = resolve_user(request, db)
    order = db.get(PaymentOrder, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    return _payment_order_out(order)


@router.post("/payments/webhook/{provider_id}", response_model=PaymentWebhookOut)
async def payment_webhook(provider_id: str, request: Request, db: Session = Depends(get_db)):
    try:
        provider = get_provider(provider_id)
    except PaymentProviderNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    raw_body = await request.body()
    try:
        event = provider.parse_webhook(raw_body=raw_body, headers=dict(request.headers))
    except WebhookVerificationError as exc:
        logger.warning("Rejected %s webhook: %s", provider.id, exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not event.order_id:
        raise HTTPException(status_code=400, detail="Webhook is missing an order reference.")

    order = db.get(PaymentOrder, event.order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    if order.provider != provider.id:
        raise HTTPException(status_code=400, detail="Webhook provider does not match this order.")

    if event.status == "paid":
        raw_amount = event.payload.get("amount") or event.payload.get("amount_pkr")
        if raw_amount not in (None, ""):
            try:
                paid_amount = int(str(raw_amount).replace(",", "").strip())
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail="Webhook amount is invalid.") from exc
            if paid_amount != order.amount:
                raise HTTPException(status_code=400, detail="Webhook amount does not match the order.")

    message = "Webhook acknowledged; order is still pending."
    if event.status == "paid" and order.status != "paid":
        user = db.get(User, order.user_id)
        if not user:
            raise HTTPException(status_code=404, detail="Order user not found.")
        user.plan = "pro"
        order.status = "paid"
        order.paid_at = datetime.utcnow()
        order.reviewed_at = datetime.utcnow()
        order.review_note = (order.review_note or "") or "Verified by provider webhook."
        message = "Payment verified; Pro plan activated."
    elif event.status == "paid":
        message = "Payment already verified; Pro plan remains active."
    elif event.status == "failed" and order.status == "pending":
        order.status = "failed"
        message = "Payment failure recorded; plan unchanged."

    order.provider_ref = event.provider_ref or order.provider_ref
    order.response_payload = event.payload
    order.updated_at = datetime.utcnow()
    db.add(order)
    db.commit()

    return PaymentWebhookOut(
        ok=True,
        order_id=order.id,
        status=order.status,
        message=message,
    )


@router.post("/admin/login")
def admin_login(payload: AdminAuthRequest):
    expected = (settings.admin_password or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="ADMIN_PASSWORD is not configured on the backend.")
    if payload.password.strip() != expected:
        raise HTTPException(status_code=401, detail="Invalid admin password.")
    return {"ok": True}


@router.get("/admin/payments", response_model=list[AdminPaymentOrderOut])
def admin_payments(request: Request, db: Session = Depends(get_db)):
    _require_admin(request)
    orders = (
        db.query(PaymentOrder)
        .options(joinedload(PaymentOrder.user))
        .order_by(PaymentOrder.created_at.desc())
        .limit(200)
        .all()
    )
    return [_admin_order_out(order) for order in orders]


@router.post("/admin/payments/{order_id}/approve", response_model=AdminApproveOut)
def admin_approve_payment(order_id: str, request: Request, db: Session = Depends(get_db)):
    _require_admin(request)
    order = db.query(PaymentOrder).options(joinedload(PaymentOrder.user)).filter(PaymentOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    user = order.user or db.get(User, order.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Order user not found.")

    user.plan = "pro"
    order.status = "paid"
    order.paid_at = order.paid_at or datetime.utcnow()
    order.reviewed_at = datetime.utcnow()
    order.review_note = "Approved by admin."
    order.updated_at = datetime.utcnow()
    db.add(user)
    db.add(order)
    db.commit()
    db.refresh(order)
    if order.user is None:
        order.user = user

    return AdminApproveOut(
        ok=True,
        order=_admin_order_out(order),
        message="Pro plan activated for this user.",
    )