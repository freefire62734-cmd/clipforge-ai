"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { DashboardStats, User, Video } from "@/lib/types";
import UploadPanel from "./UploadPanel";
import HistoryTable from "./HistoryTable";
import ClipCard from "./ClipCard";
import CheckoutPanel from "./CheckoutPanel";

const POLL_MS = 2500;

export default function Dashboard() {
  const [user, setUser] = useState<User | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [videos, setVideos] = useState<Video[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [styles, setStyles] = useState<{ id: string; label: string; pro_only: boolean }[]>([]);
  const [checkoutOpen, setCheckoutOpen] = useState(false);

  const selected = useMemo(() => videos.find(v => v.id === selectedId) || videos[0] || null, [videos, selectedId]);

  const refresh = useCallback(async () => {
    const [u, s, v] = await Promise.all([api.me(), api.dashboard(), api.videos()]);
    setUser(u); setStats(s); setVideos(v);
    setSelectedId((cur) => cur && v.some(x => x.id === cur) ? cur : (v[0]?.id ?? null));
    const st = await api.subtitleStyles(u.plan);
    setStyles(st.all);
  }, []);

  useEffect(() => { refresh().catch(e => setErr(String(e.message || e))); }, [refresh]);

  useEffect(() => {
    const hasActive = videos.some(v => ["queued","downloading","validating","transcribing","analyzing","rendering"].includes(v.status));
    if (!hasActive) return;
    const t = setInterval(() => { refresh().catch(() => {}); }, POLL_MS);
    return () => clearInterval(t);
  }, [videos, refresh]);

  const onUploadFile = async (file: File, style: string, language: string) => {
    setErr(null); setBusy(true);
    try {
      await api.upload(file, style, language);
      await refresh();
    } catch (e: any) {
      setErr(e.message || "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  const onUploadYoutube = async (url: string, style: string, language: string) => {
    setErr(null); setBusy(true);
    try {
      await api.uploadYoutube(url, style, language);
      await refresh();
    } catch (e: any) {
      setErr(e.message || "YouTube processing failed");
    } finally {
      setBusy(false);
    }
  };

  const changePlan = async (plan: "free" | "pro") => {
    setErr(null);
    try { await api.updatePlan(plan); await refresh(); }
    catch (e: any) { setErr(e.message || "Plan update failed"); }
  };

  const onCheckoutPaid = useCallback(async () => {
    await refresh().catch(() => {});
    setCheckoutOpen(false);
  }, [refresh]);

  const removeVideo = async (id: string) => {
    if (!confirm("Delete this video and generated clips?")) return;
    try { await api.deleteVideo(id); await refresh(); } catch (e: any) { setErr(e.message || "Delete failed"); }
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="logo">CF</div>
          <div>
            <div className="brand-name">ClipForge AI</div>
            <div className="muted small">Local MVP</div>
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
          <div className="plan-title">{user?.plan === "pro" ? "Pro" : "Free"}</div>
          <div className="muted small">{user?.plan === "pro" ? "Rs. 2,000/month · No watermark · HD" : "3 uploads · 5 clips · Watermark"}</div>
          <button className="btn primary full" onClick={() => setCheckoutOpen(true)}>Upgrade / pay</button>
          <div className="muted small">Demo switch (no charge):</div>
          <div className="row">
            <button className={`btn ${user?.plan === "free" ? "primary" : "ghost"}`} title="Demo only: no payment is taken" onClick={() => changePlan("free")}>Free</button>
            <button className={`btn ${user?.plan === "pro" ? "primary" : "ghost"}`} title="Demo only: no payment is taken" onClick={() => changePlan("pro")}>Pro</button>
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <h1>AI Video Clipping Dashboard</h1>
            <p className="muted">Upload videos, transcribe with Faster-Whisper, detect highlights, render 9:16 subtitled clips with FFmpeg.</p>
          </div>
          <div className="user-chip">
            <span className="dot online" /> {user?.email || "local@clipforge.ai"}
          </div>
        </header>

        {err && <div className="error banner">{err}</div>}

        <section className="stats-grid">
          <Stat label="Total Videos" value={stats?.total_videos ?? 0} />
          <Stat label="Total Clips" value={stats?.total_clips ?? 0} />
          <Stat label="Processing" value={stats?.processing_videos ?? 0} />
          <Stat label="Completed" value={stats?.completed_videos ?? 0} />
          <Stat label="Plan" value={(stats?.plan || "free").toUpperCase()} />
          <Stat label="Usage" value={`${stats?.uploads_used ?? 0}/${stats?.uploads_limit ?? "∞"} uploads`} />
        </section>

        <UploadPanel plan={(user?.plan || "free")} styles={styles} onUploadFile={onUploadFile} onUploadYoutube={onUploadYoutube} busy={busy} />

        <HistoryTable videos={videos} onSelect={setSelectedId} selectedId={selected?.id} />

        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Clip Preview & Downloads</h2>
              <p className="muted">{selected ? `Selected: ${selected.original_filename} · ${selected.status} · ${selected.progress}%` : "Select a video from history."}</p>
            </div>
            {selected && <button className="btn ghost danger" onClick={() => removeVideo(selected.id)}>Delete Video</button>}
          </div>

          {selected && ["queued","downloading","validating","transcribing","analyzing","rendering"].includes(selected.status) && (
            <div className="processing-box">
              <div className="row between"><strong>Processing</strong><span className="muted">{selected.status} · {selected.progress}%</span></div>
              <div className="progress lg"><div className="bar" style={{ width: `${selected.progress}%` }} /></div>
              <div className="muted small">Transcription/highlight detection/rendering runs locally. Keep backend terminal open.</div>
            </div>
          )}
          {selected?.error_message && <div className="error banner">{selected.error_message}</div>}

          <div className="clips-grid">
            {selected?.clips?.map((c) => <ClipCard key={c.id} clip={c} />)}
            {selected && selected.clips.length === 0 && <div className="muted">No clips yet. If processing completed with no speech, try a clearer video.</div>}
          </div>
        </section>
      </main>

      {checkoutOpen && (
        <CheckoutPanel
          onClose={() => setCheckoutOpen(false)}
          onPaid={onCheckoutPaid}
        />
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
