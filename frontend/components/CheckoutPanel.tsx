"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { Checkout, PaymentProvider } from "@/lib/types";

type Props = {
  onClose: () => void;
  onPaid: () => void;
};

export default function CheckoutPanel({ onClose, onPaid }: Props) {
  const [providers, setProviders] = useState<PaymentProvider[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [checkout, setCheckout] = useState<Checkout | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const onPaidRef = useRef(onPaid);
  const notifiedRef = useRef(false);

  useEffect(() => {
    onPaidRef.current = onPaid;
  }, [onPaid]);

  useEffect(() => {
    let alive = true;
    (async () => {
      if (!(await api.ping())) {
        if (alive) setNotice("Payment methods are shown when the local worker is online. No charge is made here.");
        if (alive) setLoading(false);
        return;
      }
      try {
        const list = await api.paymentProviders();
        if (alive) setProviders(list);
      } catch {
        if (alive) setNotice("Payment methods could not be loaded. No charge has been made.");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => { alive = false; };
  }, []);

  const refreshStatus = useCallback(async (orderId: string) => {
    const order = await api.paymentOrder(orderId);
    setStatus(order.status);
    if (order.status === "paid" && !notifiedRef.current) {
      notifiedRef.current = true;
      onPaidRef.current();
    }
    return order.status;
  }, []);

  useEffect(() => {
    if (!checkout) return;
    let alive = true;
    const poll = () => {
      refreshStatus(checkout.order_id).catch(() => {});
    };
    poll();
    const timer = setInterval(() => { if (alive) poll(); }, 2500);
    return () => { alive = false; clearInterval(timer); };
  }, [checkout, refreshStatus]);

  const startCheckout = async (providerId: string) => {
    setErr(null);
    setBusy(providerId);
    notifiedRef.current = false;
    try {
      const result = await api.createCheckout(providerId);
      setCheckout(result);
      setStatus(result.status);
      if (result.checkout_url) {
        window.open(result.checkout_url, "_blank", "noopener,noreferrer");
      }
    } catch (e: any) {
      setErr(e?.message || "Could not start checkout.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <section className="modal" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
        <div className="panel-head">
          <div>
            <h2>Upgrade to Pro</h2>
            <p className="muted">Choose a Pakistani local payment method. No charge is made by this panel itself.</p>
          </div>
          <button className="btn ghost" onClick={onClose}>Close</button>
        </div>

        <div className="checkout-summary">
          <div>
            <strong>Pro subscription</strong>
            <div className="muted small">No watermark · HD exports · all subtitle styles</div>
          </div>
          <div className="checkout-price">Rs. 2,000<span className="muted small"> / month</span></div>
        </div>

        {err && <div className="error banner">{err}</div>}
        {notice && <div className="soft-notice">{notice}</div>}
        {loading && <div className="muted">Loading payment methods…</div>}

        <div className="provider-grid">
          {providers.map((p) => (
            <button
              key={p.id}
              className={`provider-card ${p.enabled ? "ready" : ""}`}
              disabled={!p.enabled || busy !== null}
              title={p.detail}
              onClick={() => startCheckout(p.id)}
            >
              <strong>{p.label}</strong>
              <span className="muted small">{p.enabled ? "Ready" : "Not configured yet"}</span>
              <span className="muted small">{p.detail}</span>
            </button>
          ))}
        </div>

        {checkout && (
          <div className="checkout-status">
            <div className="row between">
              <strong>Order {checkout.order_id}</strong>
              <span className={`status ${status || "pending"}`}>{status || "pending"}</span>
            </div>
            <p className="muted small">{checkout.instructions}</p>
            {checkout.checkout_url && (
              <a className="btn primary" href={checkout.checkout_url} target="_blank" rel="noreferrer">
                Open payment page again
              </a>
            )}
            <button className="btn ghost" onClick={() => refreshStatus(checkout.order_id).catch((e: any) => setErr(e?.message || "Refresh failed"))}>
              Refresh status
            </button>
            {status === "paid" && <div className="success">Payment verified. Pro is active.</div>}
            {status === "failed" && <div className="warn-box">Payment was not completed. Your plan was not changed.</div>}
          </div>
        )}

        <p className="muted small">
          Pro access is activated only by a signed webhook from the configured provider. Demo plan buttons elsewhere in the app do not charge money.
        </p>
      </section>
    </div>
  );
}
