# ClipForge AI payments

Current state: **checkout scaffolding only — no live payments are enabled.**

The existing Free/Pro buttons in the sidebar are a **demo switch** and do not charge money. The new `Upgrade / pay` flow creates a server-priced order and can only activate Pro after a verified webhook.

## Provider status

The dashboard's payment dialog lists four providers:

| Provider | ID | Env prefix |
| --- | --- | --- |
| JazzCash | `jazzcash` | `JAZZCASH_*` |
| EasyPaisa | `easypaisa` | `EASYPAISA_*` |
| NayaPay | `nayapay` | `NAYAPAY_*` |
| Debit / Credit Card | `card` | `CARD_*` |

A provider is shown as **Ready** only when both its hosted checkout URL and webhook secret are configured.

## Backend env keys

Add these to `backend/.env` and restart the backend:

```dotenv
PAYMENT_RETURN_URL=https://your-frontend.example.com/?payment=return
PAYMENT_CANCEL_URL=https://your-frontend.example.com/?payment=cancel

JAZZCASH_CHECKOUT_URL=
JAZZCASH_WEBHOOK_SECRET=
JAZZCASH_WEBHOOK_HEADER=X-ClipForge-Signature

EASYPAISA_CHECKOUT_URL=
EASYPAISA_WEBHOOK_SECRET=
EASYPAISA_WEBHOOK_HEADER=X-ClipForge-Signature

NAYAPAY_CHECKOUT_URL=
NAYAPAY_WEBHOOK_SECRET=
NAYAPAY_WEBHOOK_HEADER=X-ClipForge-Signature

CARD_CHECKOUT_URL=
CARD_WEBHOOK_SECRET=
CARD_WEBHOOK_HEADER=X-ClipForge-Signature
```

`PRO_MONTHLY_PRICE_INR` remains the source of truth for the Pro price (default `2000` PKR in this MVP).

## Webhook contract

Endpoint:

```text
POST /api/payments/webhook/{provider}
```

The adapter verifies `HMAC-SHA256(raw_request_body, <PROVIDER>_WEBHOOK_SECRET)` from the configured header. Accepted header forms:

```text
X-ClipForge-Signature: sha256=<hex digest>
X-ClipForge-Signature: <hex digest>
```

Expected JSON fields (aliases are accepted):

```json
{
  "order_id": "payment order id",
  "status": "paid",
  "amount": 2000,
  "transaction_id": "provider transaction id"
}
```

Accepted paid statuses: `paid`, `success`, `succeeded`, `completed`, `approved`, `captured`, `verified`.
Failed statuses: `failed`, `failure`, `canceled`, `cancelled`, `rejected`, `declined`, `expired`.

Safety rules:

- Creating a checkout only creates a `pending` order; it never changes the plan.
- A plan is upgraded only by a signed webhook whose amount matches the order.
- Failed/duplicate webhooks never downgrade an active Pro account.
- Unconfigured providers return `503` rather than pretending to accept money.

## What still needs provider-side setup

These are account credentials you must obtain from the providers before taking real payments:

- **JazzCash:** merchant ID, password, integrity salt, registered callback URL, and the hosted checkout/payment page URL.
- **EasyPaisa:** merchant ID, store ID, hash key/token, registered callback URL, and the hosted checkout URL.
- **NayaPay:** client ID, client secret, API base URL, registered webhook endpoint, and hosted checkout URL.
- **Debit/Card:** choose one processor first (for example a Stripe Payment Link or a local PSP hosted page), then obtain its checkout URL, API/webhook secret, and dashboard callback settings.

The current adapters use a hosted checkout URL plus a signed webhook. Direct API calls can be added inside `backend/app/services/payments/providers/` once a processor is chosen and its exact API contract is known.

## Manual verification

```bash
curl https://<backend-tunnel>/api/payments/providers
curl -X POST https://<backend-tunnel>/api/payments/checkout \
  -H "Content-Type: application/json" \
  -d '{"provider":"jazzcash"}'
```

With no credentials configured, the first call returns all providers with `enabled: false`, and the second returns `503`. That is the expected safe state.
