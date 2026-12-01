"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, FALLBACK_STYLES } from "@/lib/api";
import {
  getCurrentUser,
  hydrateAuthContext,
  setDemoPlan,
  signOut,
  syncCurrentAccount,
} from "@/lib/auth";
import {
  deriveStats,
  loadVideos,
  mergeVideos,
  offlineFileVideo,
  offlineYoutubeVideo,
  saveVideos,
} from "@/lib/localData";
import { loadLocalPayments, mergeLocalPayments, saveLocalPayments } from "@/lib/paymentStore";
import { DashboardStats, User, Video } from "@/lib/types";
import AuthScreen from "./AuthScreen";
import UploadPanel from "./UploadPanel";
import HistoryTable from "./HistoryTable";
import ClipCard from "./ClipCard";
import CheckoutPanel from "./CheckoutPanel";

const POLL_MS = 2500;
const SYNC_MS = 30_000;

type WorkerStatus = "online" | "offline" | null;

export default function Dashboard() {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    setUser(hydrateAuthContext());
    setReady(true);
  }, []);

  if (!ready) return <main className="boot-screen" />;
  if (!user) return <AuthScreen onAuthenticated={setUser} />;
  return <Workspace key={user.id} user={user} onUserChange={setUser} />;
}

type WorkspaceProps = {
  user: User;
  onUserChange: (user: User | null) => void;
};

function Workspace({ user, onUserChange }: WorkspaceProps) {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [videos, setVideos] = useState<Video[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [styles, setStyles] = useState<{ id: string; label: string; pro_only: boolean }[]>(FALLBACK_STYLES);
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [workerStatus, setWorkerStatus] = useState<WorkerStatus>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const selected = useMemo(
    () => videos.find((v) => v.id === selectedId) || videos[0] || null,
    [videos, selectedId],
  );

  const loadState = useCallback(async () => {
    const activeUser = getCurrentUser() || user;
    let next = loadVideos(activeUser.id);
    let online = false;

    if (await api.ping()) {
      online = true;
      const synced = await syncCurrentAccount();
      if (synced) {
        const refreshed = getCurrentUser();
        if (refreshed && (refreshed.plan !== user.plan || refreshed.name !== user.name)) {
          onUserChange(refreshed);
        }
      }
      try {
        next = mergeVideos(next, await api.videos());
      } catch {}

      // Sync locally submitted manual payments and activate Pro if any are approved.
      try {
        const localPayments = loadLocalPayments(activeUser.id);
        const remotePayments: typeof localPayments = [];
        for (const payment of localPayments) {
          try {
            if (payment.sender_number && payment.transaction_id) {
              const syncedPayment = await api.syncManualPayment({
                order_id: payment.id,
                provider: payment.provider,
                sender_number: payment.sender_number,
                transaction_id: payment.transaction_id,
                note: payment.review_note || "",
                amount: payment.amount,
                currency: payment.currency,
              });
              remotePayments.push(syncedPayment);
              continue;
            }
          } catch {}
          try {
            remotePayments.push(await api.paymentOrder(payment.id));
          } catch {}
        }
        const merged = mergeLocalPayments(localPayments, remotePayments);
        saveLocalPayments(activeUser.id, merged);
        if (merged.some((p) => p.status === "paid")) {
          const updated = setDemoPlan("pro");
          if (updated) onUserChange(updated);
        }
      } catch {}
    }

    saveVideos(activeUser.id, next);
    setVideos(next);
    setSelectedId((current) => current && next.some((v) => v.id === current)
      ? current
      : (next[0]?.id ?? null));
    setStats(deriveStats(next, activeUser));

    if (online) {
      try {
        const result = await api.subtitleStyles(activeUser.plan);
        setStyles(result.all);
      } catch {
        setStyles(FALLBACK_STYLES);
      }
    } else {
      setStyles(FALLBACK_STYLES);
    }
  }, [user, onUserChange]);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  useEffect(() => {
    const hasActive = videos.some((v) =>
      ["queued", "downloading", "validating", "transcribing", "analyzing", "rendering"].includes(v.status),
    );
    if (!hasActive) return;
    const timer = setInterval(() => { void loadState(); }, POLL_MS);
    return () => clearInterval(timer);
  }, [videos, loadState]);

  useEffect(() => {
    const timer = setInterval(() => { void loadState(); }, SYNC_MS);
    return () => clearInterval(timer);
  }, [loadState]);

  const commitVideos = (next: Video[]) => {
    saveVideos(user.id, next);
    setVideos(next);
    setStats(deriveStats(next, user));
    setSelectedId((current) => current && next.some((v) => v.id === current) ? current : (next[0]?.id ?? null));
  };

  const submitJob = async (onlineVideo: (() => Promise<Video>), offlineVideo: () => Video) => {
    setNotice(null);
    setBusy(true);
    const online = await api.ping();
    setWorkerStatus(online ? "online" : "offline");
    try {
      if (online) {
        const video = await onlineVideo();
        commitVideos(mergeVideos(loadVideos(user.id), [video]));
        setNotice("Video worker accepted the job. Processing will appear in history.");
      } else {
        commitVideos([offlineVideo(), ...loadVideos(user.id)]);
        setNotice("Saved in Cloud Mode. This job is queued until the local video worker is online.");
      }
    } catch {
      setWorkerStatus("offline");
      commitVideos([offlineVideo(), ...loadVideos(user.id)]);
      setNotice("The local worker is offline. Your job was saved in Cloud Mode.");
    } finally {
      setBusy(false);
    }
  };

  const onUploadFile = async (file: File, style: string, language: string) => {
    await submitJob(
      async () => (await api.upload(file, style, language)).video,
      () => offlineFileVideo(user, file, style, language),
    );
  };

  const onUploadYoutube = async (url: string, style: string, language: string) => {
    await submitJob(
      async () => (await api.uploadYoutube(url, style, language)).video,
      () => offlineYoutubeVideo(user, url, style, language),
    );
  };

  const changePlan = (plan: "free" | "pro") => {
    const updated = setDemoPlan(plan);
    if (updated) onUserChange(updated);
    setNotice(`Demo plan switched to ${plan.toUpperCase()}. No payment was taken.`);
    void loadState();
  };

  const handleSignOut = () => {
    signOut();
    onUserChange(null);
  };

  const removeVideo = async (id: string) => {
    if (!confirm("Delete this video and its clips from this browser?")) return;
    const target = videos.find((v) => v.id === id);
    commitVideos(videos.filter((v) => v.id !== id));
    if (target && !target.offline_queued && await api.ping()) {
      void api.deleteVideo(id).catch(() => {});
    }
  };

  const onCheckoutPaid = useCallback(() => {
    const updated = setDemoPlan("pro");
    if (updated) onUserChange(updated);
    setCheckoutOpen(false);
    setNotice("Payment approved. Pro is now active on this account.");
    void loadState();
  }, [loadState, onUserChange]);

  const displayStats = stats || deriveStats(videos, user);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="logo">CF</div>
          <div>
            <div className="brand-name">ClipForge AI</div>
            <div className="muted small">Cloud workspace</div>
          </div>
        </div>
        <nav className="nav">
          <a className="active">Dashboard</a>
          <a>Uploads</a>
          <a>Clips</a>
          <a>History</a>
        </nav>
        <div className="sidebar-card">
          <div className="muted small">Subscription</div>
          <div className="plan-title">{user.plan === "pro" ? "Pro" : "Free"}</div>
          <div className="muted small">
            {user.plan === "pro"
              ? "Rs. 2,000/month · No watermark · HD"
              : "3 uploads · 5 clips · Watermark"}
          </div>
          <button className="btn primary full" onClick={() => setCheckoutOpen(true)}>Upgrade / pay</button>
          <div className="muted small">Demo switch (no charge):</div>
          <div className="row">
            <button className={`btn ${user.plan === "free" ? "primary" : "ghost"}`} onClick={() => changePlan("free")}>Free</button>
            <button className={`btn ${user.plan === "pro" ? "primary" : "ghost"}`} onClick={() => changePlan("pro")}>Pro</button>
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <h1>AI Video Clipping Dashboard</h1>
            <p className="muted">Upload videos, transcribe with Faster-Whisper, detect highlights, and render 9:16 subtitled clips.</p>
          </div>
          <div className="user-chip">
            <span className="dot online" />
            <span>{user.email}</span>
            <button className="link-btn" onClick={handleSignOut} title="Sign out of this browser">Sign out</button>
          </div>
        </header>

        {notice && <div className="soft-notice">{notice}</div>}

        <section className="stats-grid">
          <Stat label="Total Videos" value={displayStats.total_videos} />
          <Stat label="Total Clips" value={displayStats.total_clips} />
          <Stat label="Processing" value={displayStats.processing_videos} />
          <Stat label="Completed" value={displayStats.completed_videos} />
          <Stat label="Plan" value={displayStats.plan.toUpperCase()} />
          <Stat label="Usage" value={`${displayStats.uploads_used}/${displayStats.uploads_limit ?? "∞"} uploads`} />
        </section>

        <UploadPanel
          plan={user.plan}
          styles={styles}
          onUploadFile={onUploadFile}
          onUploadYoutube={onUploadYoutube}
          busy={busy}
          workerStatus={workerStatus}
        />

        <HistoryTable videos={videos} onSelect={setSelectedId} selectedId={selected?.id} />

        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Clip Preview &amp; Downloads</h2>
              <p className="muted">
                {selected
                  ? `Selected: ${selected.original_filename} · ${selected.status} · ${selected.progress}%`
                  : "Select a video from history."}
              </p>
            </div>
            {selected && <button className="btn ghost danger" onClick={() => removeVideo(selected.id)}>Delete Video</button>}
          </div>

          {selected?.offline_queued && (
            <div className="worker-badge offline">
              <span className="dot" /> Cloud Mode — Local Video Worker Offline
            </div>
          )}

          {selected &&
            ["queued", "downloading", "validating", "transcribing", "analyzing", "rendering"].includes(selected.status) && (
              <div className="processing-box">
                <div className="row between"><strong>Processing</strong><span className="muted">{selected.status} · {selected.progress}%</span></div>
                <div className="progress lg"><div className="bar" style={{ width: `${selected.progress}%` }} /></div>
                <div className="muted small">
                  {selected.offline_queued
                    ? "Queued in this browser. It will process when the local video worker is reachable."
                    : "The local video worker handles transcription and rendering. This cloud workspace stays open."}
                </div>
              </div>
            )}

          {selected?.error_message && !selected.offline_queued && <div className="error banner">{selected.error_message}</div>}

          <div className="clips-grid">
            {selected?.clips?.map((clip) => <ClipCard key={clip.id} clip={clip} />)}
            {selected && selected.clips.length === 0 && (
              <div className="muted">No clips yet. If processing completed with no speech, try a clearer video.</div>
            )}
          </div>
        </section>
      </main>

      {checkoutOpen && (
        <CheckoutPanel user={user} onClose={() => setCheckoutOpen(false)} onPaid={onCheckoutPaid} />
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="stat-card">
      <div className="muted small">{label}</div>
      <div className="stat-value">{value}</div>
    </div>
  );
}
