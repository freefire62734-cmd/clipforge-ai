from __future__ import annotations

from ..base import PaymentProvider


class EasyPaisaProvider(PaymentProvider):
    id = "easypaisa"
    label = "EasyPaisa"

    # Account-side values still needed for a direct API integration: merchant
    # ID, store ID, hash key/token, and the registered callback URL.
