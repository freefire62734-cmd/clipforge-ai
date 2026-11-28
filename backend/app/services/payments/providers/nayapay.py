from __future__ import annotations

from ..base import PaymentProvider


class NayaPayProvider(PaymentProvider):
    id = "nayapay"
    label = "NayaPay"

    # Account-side values still needed for a direct API integration: client ID,
    # client secret, API base URL, and the registered webhook endpoint.
