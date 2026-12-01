"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { AdminPaymentOrder } from "@/lib/types";

const KEY = "clipforge.admin.password";

export default function AdminPage() {
  const [password, setPassword] = useState("");
  const [authed, setAuthed] = useState(false);
  const [orders, setOrders] = useState<AdminPaymentOrder[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    const saved = typeof window !== "undefined" ? window.sessionStorage.getItem(KEY) || "" : "";
    if (saved) {
      setPassword(saved);
      void load(saved);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const load = async (pw: string) => {
    setBusy(true);
    setMessage(null);
    try {
      const list = await api.adminPayments(pw);
      setOrders(list);
      setAuthed(true);
      if (typeof window !== "undefined") window.sessionStorage.setItem(KEY, pw);
    } catch (e: any) {
      setAuthed(false);
      setMessage(e?.message || "Could not load admin payments.");
    } finally {
      setBusy(false);
    }
  };

  const login = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await api.adminLogin(password);
      await load(password);
    } catch (err: any) {
      setAuthed(false);
      setMessage(err?.message || "Invalid admin password.");
    } finally {
      setBusy(false);
    }
  };

  const approve = async (orderId: string) => {
    setBusy(true);
    setMessage(null);
    try {
      const result = await api.adminApprovePayment(orderId, password);
      setOrders((prev) => prev.map((o) => (o.id === orderId ? result.order : o)));
      setMessage(result.message);
    } catch (e: any) {
      setMessage(e?.message || "Approval failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="admin-page">
      <section className="admin-card">
        <div className="panel-head">
          <div>
            <h1>Payment Admin</h1>
            <p className="muted">Review JazzCash, EasyPaisa, NayaPay, and Card TID submissions. Approve to activate Pro.</p>
          </div>
          {authed && <button className="btn ghost" onClick={() => load(password)} disabled={busy}>Refresh</button>}
        </div>

        {!authed ? (
          <form className="stack" onSubmit={login}>
            <label className="field">
              <span>Admin password</span>
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="ADMIN_PASSWORD" required />
            </label>
            <button className="btn primary" type="submit" disabled={busy}>{busy ? "Checking…" : "Sign in"}</button>
          </form>
        ) : (
          <div className="stack">
            <div className="muted small">Signed in for this browser session. Password is sent only as `X-Admin-Password` to the worker.</div>
            <div className="admin-table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Date</th><th>User</th><th>Method</th><th>Sender</th><th>TID</th><th>Status</th><th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.map((o) => (
                    <tr key={o.id}>
                      <td>{new Date(o.created_at).toLocaleString()}</td>
                      <td><div>{o.user_email}</div><div className="muted small">{o.user_name} · {o.user_plan}</div></td>
                      <td>{o.provider}</td>
                      <td className="mono">{o.sender_number || "—"}</td>
                      <td className="mono">{o.transaction_id || "—"}</td>
                      <td><span className={`status ${o.status}`}>{o.status}</span></td>
                      <td>
                        {o.status === "paid" ? (
                          <span className="muted small">Approved</span>
                        ) : (
                          <button className="btn primary small" disabled={busy} onClick={() => approve(o.id)}>Approve Pro</button>
                        )}
                      </td>
                    </tr>
                  ))}
                  {orders.length === 0 && <tr><td colSpan={7} className="muted">No payment submissions yet.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {message && <div className={/approved|activated/i.test(message) ? "success" : "soft-notice"}>{message}</div>}
      </section>
    </main>
  );
}