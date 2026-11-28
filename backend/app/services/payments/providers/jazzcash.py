from __future__ import annotations

from ..base import PaymentProvider


class JazzCashProvider(PaymentProvider):
    id = "jazzcash"
    label = "JazzCash"

    # Account-side values still needed when moving beyond a hosted checkout URL:
    # merchant ID, password, integrity salt, and the callback URL registered
    # with JazzCash. These are intentionally not hard-coded here.
