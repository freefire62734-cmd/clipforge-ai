import { PaymentOrder } from "./types";

const KEY = "clipforge.payments.v1:";

function key(userId: string): string {
  return `${KEY}${userId}`;
}

export function loadLocalPayments(userId: string): PaymentOrder[] {
  if (typeof window === "undefined" || !userId) return [];
  try {
    const raw = window.localStorage.getItem(key(userId));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as PaymentOrder[]) : [];
  } catch {
    return [];
  }
}

export function saveLocalPayments(userId: string, orders: PaymentOrder[]): void {
  if (typeof window === "undefined" || !userId) return;
  try {
    window.localStorage.setItem(key(userId), JSON.stringify(orders.slice(0, 50)));
  } catch {}
}

export function upsertLocalPayment(userId: string, order: PaymentOrder): PaymentOrder[] {
  const current = loadLocalPayments(userId);
  const next = [order, ...current.filter((o) => o.id !== order.id)].sort((a, b) =>
    (b.created_at || "").localeCompare(a.created_at || ""),
  );
  saveLocalPayments(userId, next);
  return next;
}

export function mergeLocalPayments(local: PaymentOrder[], remote: PaymentOrder[]): PaymentOrder[] {
  const byId = new Map<string, PaymentOrder>();
  for (const order of local) byId.set(order.id, order);
  for (const order of remote) byId.set(order.id, { ...byId.get(order.id), ...order });
  return Array.from(byId.values()).sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""));
}