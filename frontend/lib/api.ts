import { AdminPaymentOrder, Checkout, DashboardStats, PaymentConfig, PaymentOrder, PaymentProvider, User, Video } from "./types";

const configuredUrl = (process.env.NEXT_PUBLIC_API_URL || "").trim();
const apiPort = (process.env.NEXT_PUBLIC_API_PORT || "8002").trim();
const AUTH_KEY = "clipforge.auth.v1";

export const FALLBACK_STYLES = [
  { id: "bold_yellow", label: "Bold Yellow", pro_only: false },
  { id: "clean_white", label: "Clean White", pro_only: false },
  { id: "neon_cyan", label: "Neon Cyan", pro_only: true },
];

export type AccountSyncPayload = {
  id: string;
  email: string;
  name: string;
  plan: "free" | "pro";
  passwordHash: string;
};

type ApiUserContext = { id: string; email: string };

let apiUserContext: ApiUserContext | null = null;

/** Called by the auth store so worker requests are scoped to the signed-in account. */
export function setApiUserContext(user: ApiUserContext | null): void {
  apiUserContext = user ? { id: user.id, email: user.email } : null;
}

function readStoredContext(): ApiUserContext | null {
  if (typeof window === "undefined") return apiUserContext;
  try {
    const raw = window.localStorage.getItem(AUTH_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { currentUserId?: string; accounts?: { id: string; email: string }[] };
    const account = parsed.accounts?.find((a) => a.id === parsed.currentUserId);
    return account ? { id: account.id, email: account.email } : null;
  } catch {
    return null;
  }
}

function authHeaders(extra?: HeadersInit): Headers {
  const headers = new Headers(extra || {});
  // LocalTunnel otherwise returns a 511 password interstitial to browsers.
  headers.set("bypass-tunnel-reminder", "true");
  const ctx = apiUserContext || readStoredContext();
  if (ctx) {
    headers.set("X-ClipForge-User-Id", ctx.id);
    headers.set("X-ClipForge-Email", ctx.email);
  }
  return headers;
}

function resolveApiBase(): string {
  if (configuredUrl) return configuredUrl.replace(/\/+$/, "");
  if (typeof window !== "undefined" && window.location.hostname) {
    return `${window.location.protocol || "http:"}//${window.location.hostname}:${apiPort}`;
  }
  return `http://127.0.0.1:${apiPort}`;
}

export const API_BASE = resolveApiBase();

function workerOffline(): Error {
  return new Error("Local video worker is offline.");
}

function withTimeout(timeoutMs: number): { signal: AbortSignal; cancel: () => void } {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  return { signal: controller.signal, cancel: () => clearTimeout(timer) };
}

async function req<T>(path: string, init?: RequestInit, timeoutMs = 10000): Promise<T> {
  const { signal, cancel } = withTimeout(timeoutMs);
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: authHeaders(init?.headers),
      signal: init?.signal || signal,
      cache: "no-store",
    });
  } catch {
    throw workerOffline();
  } finally {
    cancel();
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  /** Silent reachability check. Never throws and is never shown as an error. */
  ping: async (): Promise<boolean> => {
    const { signal, cancel } = withTimeout(2000);
    try {
      const res = await fetch(`${API_BASE}/api/health`, { cache: "no-store", signal, headers: authHeaders() });
      return res.ok;
    } catch {
      return false;
    } finally {
      cancel();
    }
  },
  authSignUp: (payload: AccountSyncPayload) => req<User>("/api/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }, 5000),
  authSignIn: (email: string, passwordHash: string) => req<User>("/api/auth/signin", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, passwordHash }),
  }, 5000),
  authSync: (payload: AccountSyncPayload) => req<User>("/api/auth/sync", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }, 5000),
  me: () => req<User>("/api/me", undefined, 5000),
  updatePlan: (plan: "free" | "pro") =>
    req<User>("/api/me/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan }),
    }, 5000),
  dashboard: () => req<DashboardStats>("/api/dashboard", undefined, 5000),
  videos: () => req<Video[]>("/api/videos", undefined, 5000),
  video: (id: string) => req<Video>(`/api/videos/${id}`, undefined, 5000),
  subtitleStyles: (plan: "free" | "pro") =>
    req<{ available: string[]; all: { id: string; label: string; pro_only: boolean }[] }>(
      `/api/subtitle-styles?plan=${plan}`, undefined, 5000,
    ),
  upload: async (file: File, subtitleStyle: string, subtitleLanguage: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("subtitle_style", subtitleStyle);
    fd.append("subtitle_language", subtitleLanguage);
    const { signal, cancel } = withTimeout(30000);
    let res: Response;
    try {
      res = await fetch(`${API_BASE}/api/videos/upload`, {
        method: "POST",
        headers: authHeaders(),
        body: fd,
        signal,
      });
    } catch {
      throw workerOffline();
    } finally {
      cancel();
    }
    if (!res.ok) {
      let detail = `Upload failed (${res.status})`;
      try { const d = await res.json(); detail = d.detail || detail; } catch {}
      throw new Error(detail);
    }
    return res.json() as Promise<{ video: Video; message: string }>;
  },
  uploadYoutube: (youtubeUrl: string, subtitleStyle: string, subtitleLanguage: string) =>
    req<{ video: Video; message: string }>("/api/videos/youtube", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        youtube_url: youtubeUrl,
        subtitle_style: subtitleStyle,
        subtitle_language: subtitleLanguage,
      }),
    }, 30000),
  clipUrl: (clipId: string, kind: "preview" | "download") => `${API_BASE}/api/clips/${clipId}/${kind}`,
  deleteVideo: (id: string) => req<{ ok: boolean }>(`/api/videos/${id}`, { method: "DELETE" }, 5000),
  paymentProviders: () => req<PaymentProvider[]>("/api/payments/providers", undefined, 5000),
  paymentConfig: () => req<PaymentConfig>("/api/payments/config", undefined, 5000),
  createCheckout: (provider: string) =>
    req<Checkout>("/api/payments/checkout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider }),
    }, 10000),
  paymentOrder: (orderId: string) => req<PaymentOrder>(`/api/payments/orders/${orderId}`, undefined, 5000),
  submitManualPayment: (orderId: string, payload: { sender_number: string; transaction_id: string; note?: string }) =>
    req<PaymentOrder>(`/api/payments/orders/${orderId}/submit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }, 10000),
  syncManualPayment: (payload: { order_id?: string; provider: string; sender_number: string; transaction_id: string; note?: string; amount?: number; currency?: string }) =>
    req<PaymentOrder>("/api/payments/manual-sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }, 10000),
  adminLogin: (password: string) =>
    req<{ ok: boolean }>("/api/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password }),
    }, 10000),
  adminPayments: (password: string) =>
    req<AdminPaymentOrder[]>("/api/admin/payments", {
      headers: { "X-Admin-Password": password },
    }, 10000),
  adminApprovePayment: (orderId: string, password: string) =>
    req<{ ok: boolean; order: AdminPaymentOrder; message: string }>(`/api/admin/payments/${orderId}/approve`, {
      method: "POST",
      headers: { "X-Admin-Password": password },
    }, 10000),
};
