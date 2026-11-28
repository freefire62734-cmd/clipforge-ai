from __future__ import annotations

from ..base import PaymentProvider


class CardProvider(PaymentProvider):
    id = "card"
    label = "Debit / Credit Card"

    # Pick one card processor first (e.g. a Stripe Payment Link or a local PSP
    # hosted page), then set CARD_CHECKOUT_URL and CARD_WEBHOOK_SECRET.
