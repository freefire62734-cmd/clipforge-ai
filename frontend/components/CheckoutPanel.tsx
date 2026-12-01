"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { loadLocalPayments, upsertLocalPayment } from "@/lib/paymentStore";
import { Checkout, PaymentConfig, PaymentOrder, PaymentProvider, User } from "@/lib/types";

type Props = {
  user: User;
  onClose: () => void;
  onPaid: () => void;
};

type Method = "jazzcash" | "easypaisa" | "nayapay" | "card";

const METHODS: { id: Method; label: string }[] = [
  { id: "jazzcash", label: "JazzCash" },
  { id: "easypaisa", label: "EasyPaisa" },
  { id: "nayapay", label: "NayaPay" },
  { id: "card", label: "Debit Card" },
];

const FALLBACK_CONFIG: PaymentConfig = {
  jazzcash_number: (process.env.NEXT_PUBLIC_JAZZCASH_NUMBER || "").trim(),
  jazzcash_iban: (process.env.NEXT_PUBLIC_JAZZCASH_IBAN || "").trim(),
  account_title: (process.env.NEXT_PUBLIC_ACCOUNT_TITLE || "").trim(),
  card_checkout_url: (process.env.NEXT_PUBLIC_CARD_CHECKOUT_URL || "").trim(),
  amount: 2000,
  currency: "PKR",
};

function uid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID().replace(/-/g, "");
  }
  return `${Date.now().toString(16)}${Math.random().toString(16).slice(2)}`.padEnd(32, "0").slice(0, 32);
}

function providerLabel(id: string): string {
  return METHODS.find((m) => m.id === id)?.label || id;
}

function CopyButton({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="btn ghost small"
      disabled={!value}
      onClick={async () => {
        if (!value) return;
        try {
          await navigator.clipboard.writeText(value);
          setCopied(true);
          setTimeout(() => setCopied(false), 1200);
        } catch {}
      }}
    >
      {copied ? "Copied" : label}
    </button>
  );
}

export default function CheckoutPanel({ user, onClose, onPaid }: Props) {
  const [method, setMethod] = useState<Method>("jazzcash");
  const [providers, setProviders] = useState<PaymentProvider[]>([]);
  const [config, setConfig] = useState<PaymentConfig>(FALLBACK_CONFIG);
  const [checkout, setCheckout] = useState<Checkout | null>(null);
  const [order, setOrder] = useState<PaymentOrder | null>(null);
  const [senderNumber, setSenderNumber] = useState("");
  const [transactionId, setTransactionId] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const activeProvider = useMemo(() => providers.find((p) => p.id === method), [providers, method]);
  const cardGatewayUrl = config.card_checkout_url || checkout?.checkout_url || (activeProvider?.checkout_available ? checkout?.checkout_url : null);

  useEffect(() => {
    let alive = true;
    (async () => {
      const online = await api.ping();
      if (!online) {
        if (alive) setMessage("Cloud Mode: worker is offline. You can still submit your TID; it will sync for admin review when the worker comes online.");
        return;
      }
      try {
        const [providerList, remoteConfig] = await Promise.all([api.paymentProviders(), api.paymentConfig()]);
        if (!alive) return;
        setProviders(providerList);
        setConfig({
          jazzcash_number: remoteConfig.jazzcash_number || FALLBACK_CONFIG.jazzcash_number,
          jazzcash_iban: remoteConfig.jazzcash_iban || FALLBACK_CONFIG.jazzcash_iban,
          account_title: remoteConfig.account_title || FALLBACK_CONFIG.account_title,
          card_checkout_url: remoteConfig.card_checkout_url || FALLBACK_CONFIG.card_checkout_url,
          amount: remoteConfig.amount || FALLBACK_CONFIG.amount,
          currency: remoteConfig.currency || "PKR",
        });
      } catch {
        if (alive) setMessage("Could not load live payment config. You can still submit a manual TID.");
      }
    })();
    return () => { alive = false; };
  }, []);

  const refreshStatus = useCallback(async (orderId: string) => {
    if (!(await api.ping())) return "pending";
    try {
      const remote = await api.paymentOrder(orderId);
      setOrder(remote);
      setStatus(remote.status);
      upsertLocalPayment(user.id, remote);
      if (remote.status === "paid") onPaid();
      return remote.status;
    } catch {
      return "pending";
    }
  }, [onPaid, user.id]);

  useEffect(() => {
    if (!checkout?.order_id) return;
    let alive = true;
    const poll = () => { void refreshStatus(checkout.order_id); };
    poll();
    const timer = setInterval(() => { if (alive) poll(); }, 4000);
    return () => { alive = false; clearInterval(timer); };
  }, [checkout?.order_id, refreshStatus]);

  const ensureOrder = useCallback(async (): Promise<Checkout> => {
    if (checkout && checkout.provider === method) return checkout;
    if (await api.ping()) {
      const created = await api.createCheckout(method);
      setCheckout(created);
      setStatus(created.status);
      upsertLocalPayment(user.id, {
        id: created.order_id,
        provider: created.provider,
        amount: created.amount,
        currency: created.currency,
        status: created.status,
        created_at: new Date().toISOString(),
        paid_at: null,
      });
      return created;
    }
    const local: Checkout = {
      order_id: uid(),
      provider: method,
      amount: config.amount,
      currency: config.currency,
      status: "pending",
      checkout_url: method === "card" ? config.card_checkout_url || null : null,
      instructions: "Saved locally. Submit TID now and it will sync when the local worker is online.",
      manual_available: true,
    };
    setCheckout(local);
    setStatus(local.status);
    upsertLocalPayment(user.id, {
      id: local.order_id,
      provider: local.provider,
      amount: local.amount,
      currency: local.currency,
      status: local.status,
      created_at: new Date().toISOString(),
      paid_at: null,
    });
    return local;
  }, [checkout, config.amount, config.card_checkout_url, config.currency, method, user.id]);

  const submitTid = async () => {
    const sender = senderNumber.trim();
    const tid = transactionId.trim();
    if (!sender || !tid) {
      setMessage("Enter your sender account/number and Transaction ID (TID).");
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const current = await ensureOrder();
      const payload = { sender_number: sender, transaction_id: tid, note: note.trim() };
      if (await api.ping()) {
        const saved = await api.submitManualPayment(current.order_id, payload);
        setOrder(saved);
        setStatus(saved.status);
        upsertLocalPayment(user.id, saved);
        setMessage("TID submitted for review. Pro activates after admin approval or verified webhook.");
      } else {
        const localOrder: PaymentOrder = {
          id: current.order_id,
          provider: current.provider,
          amount: current.amount,
          currency: current.currency,
          status: "pending",
          sender_number: sender,
          transaction_id: tid,
          review_note: note.trim() || "Awaiting worker sync/admin review.",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          paid_at: null,
        };
        upsertLocalPayment(user.id, localOrder);
        setOrder(localOrder);
        setStatus("pending");
        setMessage("Saved locally in Cloud Mode. It will sync for admin review when the worker is online.");
      }
    } catch (e: any) {
      setMessage(e?.message || "Could not submit payment details. No charge was made.");
    } finally {
      setBusy(false);
    }
  };

  const openCardCheckout = async () => {
    setBusy(true);
    setMessage(null);
    try {
      const current = await ensureOrder();
      const url = current.checkout_url || config.card_checkout_url;
      if (url) {
        window.open(url, "_blank", "noopener,noreferrer");
        setMessage("Card gateway opened in a new tab. If your card app paid via Raast/IBFT to JazzCash, submit the TID below.");
      } else {
        setMessage("No card gateway URL is configured. Use Raast/IBFT card transfer to the JazzCash account below and submit your TID.");
      }
    } finally {
      setBusy(false);
    }
  };

  const methodInstruction = method === "card"
    ? "Pay by debit card gateway if configured, or transfer instantly via Raast/IBFT from your card/bank app to the JazzCash account/IBAN below, then submit the TID."
    : `${providerLabel(method)} users can transfer directly to this JazzCash / Raast IBAN instantly, then submit the Transaction ID (TID) for approval.`;

  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <section className="modal payment-modal" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
        <div className="panel-head">
          <div>
            <h2>Upgrade to Pro</h2>
            <p className="muted">Rs. {config.amount.toLocaleString()}/month. Pay via JazzCash, EasyPaisa, NayaPay, or Debit Card.</p>
          </div>
          <button className="btn ghost" onClick={onClose}>Close</button>
        </div>

        <div className="pay-tabs" role="tablist" aria-label="Payment methods">
          {METHODS.map((m) => (
            <button
              key={m.id}
              type="button"
              role="tab"
              aria-selected={method === m.id}
              className={`pay-tab ${method === m.id ? "active" : ""}`}
              onClick={() => { setMethod(m.id); setMessage(null); }}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="payment-destination">
          <div className="row between wrap">
            <strong>Destination JazzCash account</strong>
            <span className="muted small">All methods settle here</span>
          </div>
          <div className="copy-row">
            <div><div className="muted small">Account title</div><div>{config.account_title || "Set NEXT_PUBLIC_ACCOUNT_TITLE"}</div></div>
            <CopyButton value={config.account_title} label="Copy" />
          </div>
          <div className="copy-row">
            <div><div className="muted small">JazzCash number</div><div>{config.jazzcash_number || "Set NEXT_PUBLIC_JAZZCASH_NUMBER"}</div></div>
            <CopyButton value={config.jazzcash_number} label="Copy" />
          </div>
          <div className="copy-row">
            <div><div className="muted small">JazzCash / Raast IBAN</div><div className="mono">{config.jazzcash_iban || "Set NEXT_PUBLIC_JAZZCASH_IBAN"}</div></div>
            <CopyButton value={config.jazzcash_iban} label="Copy" />
          </div>
          <p className="muted small">{methodInstruction}</p>
        </div>

        {method === "card" && (
          <div className="card-actions">
            <button className="btn primary" type="button" disabled={busy} onClick={openCardCheckout}>
              {config.card_checkout_url ? "Open card checkout" : "Use card transfer + TID"}
            </button>
            <div className="muted small">Gateway checkout is used when `NEXT_PUBLIC_CARD_CHECKOUT_URL` / backend card checkout is configured; otherwise use Raast/IBFT + TID.</div>
          </div>
        )}

        <div className="manual-form">
          <label className="field">
            <span>Sender account / number</span>
            <input value={senderNumber} onChange={(e) => setSenderNumber(e.target.value)} placeholder={method === "card" ? "Card/bank sender reference" : `${providerLabel(method)} number`} />
          </label>
          <label className="field">
            <span>Transaction ID (TID)</span>
            <input value={transactionId} onChange={(e) => setTransactionId(e.target.value)} placeholder="Enter TID / reference" />
          </label>
          <label className="field">
            <span>Note (optional)</span>
            <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Any detail for admin review" />
          </label>
          <button className="btn primary" type="button" disabled={busy} onClick={submitTid}>
            {busy ? "Submitting…" : "Submit for verification"}
          </button>
        </div>

        {message && <div className="soft-notice">{message}</div>}

        {(checkout || order) && (
          <div className="checkout-status">
            <div className="row between">
              <strong>Order {(order?.id || checkout?.order_id || "").slice(0, 12)}</strong>
              <span className={`status ${status || order?.status || "pending"}`}>{status || order?.status || "pending"}</span>
            </div>
            <div className="muted small">Method: {providerLabel(order?.provider || checkout?.provider || method)}. Admin approval or verified webhook activates Pro.</div>
            {checkout?.checkout_url && (
              <a className="btn ghost" href={checkout.checkout_url} target="_blank" rel="noreferrer">Open gateway again</a>
            )}
          </div>
        )}

        <p className="muted small">Manual submissions are saved locally on Vercel and synced to backend SQLite when the worker is online. No broken 511/fetch error is shown if the worker is offline.</p>
      </section>
    </div>
  );
}