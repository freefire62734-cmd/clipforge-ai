from __future__ import annotations

from ...core.config import settings
from .base import PaymentProvider, PaymentProviderNotConfigured, ProviderInfo
from .providers import CardProvider, EasyPaisaProvider, JazzCashProvider, NayaPayProvider


def _build() -> dict[str, PaymentProvider]:
    common = {
        "return_url": settings.payment_return_url,
        "cancel_url": settings.payment_cancel_url,
    }
    providers: list[PaymentProvider] = [
        JazzCashProvider(
            checkout_url=settings.jazzcash_checkout_url,
            webhook_secret=settings.jazzcash_webhook_secret,
            webhook_header=settings.jazzcash_webhook_header,
            **common,
        ),
        EasyPaisaProvider(
            checkout_url=settings.easypaisa_checkout_url,
            webhook_secret=settings.easypaisa_webhook_secret,
            webhook_header=settings.easypaisa_webhook_header,
            **common,
        ),
        NayaPayProvider(
            checkout_url=settings.nayapay_checkout_url,
            webhook_secret=settings.nayapay_webhook_secret,
            webhook_header=settings.nayapay_webhook_header,
            **common,
        ),
        CardProvider(
            checkout_url=settings.card_checkout_url,
            webhook_secret=settings.card_webhook_secret,
            webhook_header=settings.card_webhook_header,
            **common,
        ),
    ]
    return {p.id: p for p in providers}


PROVIDERS = _build()


def list_provider_info() -> list[ProviderInfo]:
    return [p.info() for p in PROVIDERS.values()]


def get_provider(provider_id: str) -> PaymentProvider:
    provider = PROVIDERS.get((provider_id or "").strip().lower())
    if not provider:
        raise PaymentProviderNotConfigured(
            "Unknown payment provider. Use jazzcash, easypaisa, nayapay, or card."
        )
    return provider
