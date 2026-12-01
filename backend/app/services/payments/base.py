from __future__ import annotations

import hashlib
import hmac
import json
from abc import ABC
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlencode

PAID_STATUSES = {"paid", "success", "succeeded", "completed", "approved", "captured", "verified"}
FAILED_STATUSES = {"failed", "failure", "canceled", "cancelled", "rejected", "declined", "expired"}


class PaymentProviderNotConfigured(RuntimeError):
    """Raised before a provider has its hosted checkout URL and webhook secret."""


class WebhookVerificationError(RuntimeError):
    """Raised when a callback cannot be authenticated; never upgrade a plan."""


@dataclass
class ProviderInfo:
    id: str
    label: str
    enabled: bool
    detail: str
    manual_available: bool = True
    checkout_available: bool = False


@dataclass
class CheckoutResult:
    checkout_url: str | None
    status: str = "pending"
    provider_ref: str | None = None
    instructions: str = ""


@dataclass
class WebhookResult:
    order_id: str | None
    provider_ref: str | None
    status: str  # paid | failed | pending
    payload: dict[str, Any]


class PaymentProvider(ABC):
    """Shared hosted-checkout adapter.

    This deliberately does not accept arbitrary client amounts: the backend
    price is the source of truth. A provider becomes enabled only when both a
    hosted checkout URL and a webhook secret are configured.
    """

    id: str = "base"
    label: str = "Base"

    def __init__(
        self,
        *,
        checkout_url: str,
        webhook_secret: str,
        webhook_header: str,
        return_url: str = "",
        cancel_url: str = "",
    ) -> None:
        self.checkout_url = checkout_url.strip()
        self.webhook_secret = webhook_secret.strip()
        self.webhook_header = webhook_header.strip() or "X-ClipForge-Signature"
        self.return_url = return_url.strip()
        self.cancel_url = cancel_url.strip()

    @property
    def enabled(self) -> bool:
        return bool(self.checkout_url and self.webhook_secret)

    def info(self) -> ProviderInfo:
        if self.enabled:
            detail = "Instant gateway checkout is configured. Manual TID verification is also available."
        else:
            detail = "Submit your TID for manual verification, or configure a hosted checkout gateway."
        return ProviderInfo(
            id=self.id,
            label=self.label,
            enabled=self.enabled,
            detail=detail,
            manual_available=True,
            checkout_available=self.enabled,
        )

    def create_checkout(self, *, order_id: str, amount: int, currency: str) -> CheckoutResult:
        if not self.enabled:
            raise PaymentProviderNotConfigured(self.info().detail)
        url = self._build_checkout_url(order_id, amount, currency)
        return CheckoutResult(
            checkout_url=url,
            status="pending",
            provider_ref=order_id,
            instructions=(
                "Complete payment on the provider page. Pro access is enabled automatically "
                "only after the signed webhook is received."
            ),
        )

    def parse_webhook(self, *, raw_body: bytes, headers: Mapping[str, str]) -> WebhookResult:
        if not self.webhook_secret:
            raise WebhookVerificationError("Webhook secret is not configured.")
        self._verify_signature(raw_body, headers)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WebhookVerificationError(f"Webhook body is not valid JSON: {exc}") from exc
        if not isinstance(payload, dict):
            raise WebhookVerificationError("Webhook body must be a JSON object.")

        lower = {str(k).lower(): v for k, v in payload.items()}
        order_id = self._first(lower, ("order_id", "merchant_reference", "merchant_ref", "reference", "orderid"))
        provider_ref = self._first(lower, ("transaction_id", "payment_id", "payment_reference", "txn_id", "id"))
        raw_status = self._first(lower, ("status", "payment_status", "transaction_status", "result"))
        status = self._normalize_status(raw_status)
        return WebhookResult(
            order_id=str(order_id) if order_id else None,
            provider_ref=str(provider_ref) if provider_ref else None,
            status=status,
            payload=payload,
        )

    def _build_checkout_url(self, order_id: str, amount: int, currency: str) -> str:
        params: dict[str, str] = {
            "order_id": order_id,
            "amount": str(amount),
            "currency": currency,
        }
        if self.return_url:
            params["return_url"] = self.return_url
        if self.cancel_url:
            params["cancel_url"] = self.cancel_url
        separator = "&" if "?" in self.checkout_url else "?"
        return f"{self.checkout_url}{separator}{urlencode(params)}"

    def _verify_signature(self, raw_body: bytes, headers: Mapping[str, str]) -> None:
        token = ""
        for key, value in headers.items():
            if key.lower() == self.webhook_header.lower():
                token = str(value)
                break
        if not token:
            raise WebhookVerificationError(f"Missing signature header {self.webhook_header}.")
        if token.lower().startswith("sha256="):
            token = token[7:].strip()
        expected = hmac.new(self.webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(token, expected):
            raise WebhookVerificationError("Invalid webhook signature.")

    @staticmethod
    def _first(data: dict[str, Any], keys: tuple[str, ...]) -> Any:
        for key in keys:
            value = data.get(key)
            if value not in (None, ""):
                return value
        return None

    @staticmethod
    def _normalize_status(raw: Any) -> str:
        value = str(raw or "").strip().lower()
        if value in PAID_STATUSES:
            return "paid"
        if value in FAILED_STATUSES:
            return "failed"
        return "pending"
