import { Checkout, DashboardStats, PaymentOrder, PaymentProvider, User, Video } from "./types";

const configuredUrl = (process.env.NEXT_PUBLIC_API_URL || "").trim();
const apiPort = (process.env.NEXT_PUBLIC_API_PORT || "8002").trim();

/**
 * Explicit NEXT_PUBLIC_API_URL wins. Otherwise, when the frontend is opened from
 * a LAN IP or phone, call the backend on the same host (great for mobile testing).
 */
function resolveApiBase(): string {
  if (configuredUrl) return configuredUrl.replace(/\/+$/, "");
  if (typeof window !== "undefined" && window.location.hostname) {
    return `${window.location.protocol || "http:"}//${window.location.hostname}:${apiPort}`;
  }
  return `http://127.0.0.1:${apiPort}`;
}

export const API_BASE = resolveApiBase();

function reachError(e: any): string {
  return `Cannot reach backend at ${API_BASE}. Set NEXT_PUBLIC_API_URL and start the backend with "python run.py". (${e?.message || "network error"})`;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { ...(init?.headers || {}) },
      cache: "no-store",
    });
  } catch (e: any) {
    throw new Error(reachError(e));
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
  me: () => req<User>("/api/me"),
  updatePlan: (plan: "free" | "pro") =>
    req<User>("/api/me/plan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ plan }) }),
  dashboard: () => req<DashboardStats>("/api/dashboard"),
  videos: () => req<Video[]>("/api/videos"),
  video: (id: string) => req<Video>(`/api/videos/${id}`),
  subtitleStyles: (plan: "free" | "pro") => req<{ available: string[]; all: { id: string; label: string; pro_only: boolean }[] }>(`/api/subtitle-styles?plan=${plan}`),
  upload: async (file: File, subtitleStyle: string, subtitleLanguage: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("subtitle_style", subtitleStyle);
    fd.append("subtitle_language", subtitleLanguage);
    let res: Response;
    try {
      res = await fetch(`${API_BASE}/api/videos/upload`, { method: "POST", body: fd });
    } catch (e: any) {
      throw new Error(reachError(e));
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
      body: JSON.stringify({ youtube_url: youtubeUrl, subtitle_style: subtitleStyle, subtitle_language: subtitleLanguage }),
    }),
  clipUrl: (clipId: string, kind: "preview" | "download") => `${API_BASE}/api/clips/${clipId}/${kind}`,
  deleteVideo: (id: string) => req<{ ok: boolean }>(`/api/videos/${id}`, { method: "DELETE" }),
  paymentProviders: () => req<PaymentProvider[]>("/api/payments/providers"),
  createCheckout: (provider: string) =>
    req<Checkout>("/api/payments/checkout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider }),
    }),
  paymentOrder: (orderId: string) => req<PaymentOrder>(`/api/payments/orders/${orderId}`),
};
