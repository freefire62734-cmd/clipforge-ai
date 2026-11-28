from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import get_db
from ..models.db_models import PaymentOrder, User, uid
from ..schemas.schemas import (
    CheckoutOut,
    CheckoutRequest,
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

logger = logging.getLogger(__name__)
router = APIRouter()


def _default_user(db: Session) -> User:
    user = db.query(User).filter(User.email == "local@clipforge.ai").first()
    if not user:
        user = User(email="local@clipforge.ai", name="Local User", plan="free")
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


@router.get("/payments/providers", response_model=list[PaymentProviderOut])
def payment_providers():
    return list_provider_info()


@router.post("/payments/checkout", response_model=CheckoutOut)
def create_checkout(payload: CheckoutRequest, db: Session = Depends(get_db)):
    try:
        provider = get_provider(payload.provider)
    except PaymentProviderNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = _default_user(db)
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
    except PaymentProviderNotConfigured as exc:
        order.status = "cancelled"
        order.response_payload = {"error": str(exc)}
        db.add(order)
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    order.checkout_url = result.checkout_url
    order.provider_ref = result.provider_ref
    order.response_payload = {"instructions": result.instructions}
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
        instructions=result.instructions,
    )


@router.get("/payments/orders/{order_id}", response_model=PaymentOrderOut)
def payment_order(order_id: str, db: Session = Depends(get_db)):
    order = db.get(PaymentOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    return order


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
