"use client";

import React, { useState } from "react";

type Props = {
  plan: "free" | "pro";
  styles: { id: string; label: string; pro_only: boolean }[];
  onUploadFile: (file: File, style: string, language: string) => Promise<void>;
  onUploadYoutube: (url: string, style: string, language: string) => Promise<void>;
  busy: boolean;
  workerStatus: "online" | "offline" | null;
};

export default function UploadPanel({ plan, styles, onUploadFile, onUploadYoutube, busy, workerStatus }: Props) {
  const [mode, setMode] = useState<"file" | "youtube">("file");
  const [file, setFile] = useState<File | null>(null);
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [style, setStyle] = useState("bold_yellow");
  const [language, setLanguage] = useState("auto");
  const [err, setErr] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    if (mode === "file") {
      if (!file) return setErr("Select an MP4 or MOV file.");
      const ext = file.name.toLowerCase().split(".").pop();
      if (!ext || !["mp4", "mov"].includes(ext)) return setErr("Only MP4 and MOV files are allowed.");
      if (file.size > 500 * 1024 * 1024) return setErr("File too large (max 500MB for MVP).");
      await onUploadFile(file, style, language);
      setFile(null);
      (e.target as HTMLFormElement).reset();
      setMode("file");
    } else {
      const url = youtubeUrl.trim();
      if (!url) return setErr("Paste a YouTube URL.");
      if (!/^https?:\/\/(www\.)?(youtube\.com|youtu\.be|m\.youtube\.com|music\.youtube\.com)\//i.test(url)) {
        return setErr("Enter a valid YouTube URL.");
      }
      try {
        await onUploadYoutube(url, style, language);
        setYoutubeUrl("");
      } catch (e: any) {
        setErr(e?.message || "YouTube processing failed");
      }
    }
  };

  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h2>Create Clips</h2>
          <p className="muted">Upload MP4/MOV or paste a YouTube URL. Faster-Whisper transcribes; FFmpeg renders 9:16 clips.</p>
        </div>
        <span className={`badge ${plan}`}>{plan.toUpperCase()} PLAN</span>
      </div>
      <form onSubmit={submit} className="upload-grid">
        <div className="stack">
          <div className="row">
            <button type="button" className={`btn ${mode === "file" ? "primary" : "ghost"}`} onClick={() => setMode("file")}>
              Local File
            </button>
            <button type="button" className={`btn ${mode === "youtube" ? "primary" : "ghost"}`} onClick={() => setMode("youtube")}>
              YouTube URL
            </button>
          </div>

          {mode === "file" ? (
            <label className="dropzone">
              <input
                type="file"
                accept=".mp4,.mov,video/mp4,video/quicktime"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
              <div className="dropzone-inner">
                <div className="dz-icon">+</div>
                <div>{file ? file.name : "Choose video file"}</div>
                <div className="muted small">{file ? `${(file.size / (1024 * 1024)).toFixed(1)} MB` : "MP4/MOV, max 500MB"}</div>
              </div>
            </label>
          ) : (
            <div className="dropzone" style={{ display: "grid", padding: 20, alignContent: "center", gap: 10, cursor: "default" }}>
              <label htmlFor="yt-url-input" className="muted small">Paste YouTube link</label>
              <input
                id="yt-url-input"
                type="text"
                inputMode="url"
                autoComplete="off"
                spellCheck={false}
                placeholder="https://www.youtube.com/watch?v=..."
                value={youtubeUrl}
                onClick={(e) => e.stopPropagation()}
                onMouseDown={(e) => e.stopPropagation()}
                onChange={(e) => setYoutubeUrl(e.target.value)}
                onPaste={(e) => {
                  const pasted = e.clipboardData.getData("text");
                  if (pasted) {
                    e.preventDefault();
                    setYoutubeUrl(pasted.trim());
                  }
                }}
                style={{
                  width: "100%",
                  position: "relative",
                  zIndex: 5,
                  background: "#0d1526",
                  color: "#ffffff",
                  border: "1px solid #475569",
                  borderRadius: 10,
                  padding: "12px 14px",
                  fontSize: 14,
                  outline: "none",
                }}
              />
              <div className="muted small">The backend downloads the video via yt-dlp and runs the same clipping/subtitle pipeline.</div>
            </div>
          )}
        </div>

        <div className="stack">
          <label className="field">
            <span>Subtitle Language</span>
            <select value={language} onChange={(e) => setLanguage(e.target.value)}>
              <option value="auto">Auto Detect</option>
              <option value="ur">Urdu (ur)</option>
              <option value="hi">Hindi (hi)</option>
              <option value="en">English (en)</option>
            </select>
          </label>

          <label className="field">
            <span>Subtitle Style</span>
            <select value={style} onChange={(e) => setStyle(e.target.value)}>
              {styles.map((s) => (
                <option key={s.id} value={s.id} disabled={s.pro_only && plan === "free"}>
                  {s.label} {s.pro_only && plan === "free" ? "(Pro)" : ""}
                </option>
              ))}
            </select>
          </label>

          <div className="muted small">Free: 3 uploads, 5 clips total, watermark. Pro: no watermark, HD, all styles (Rs. 2,000/mo design).</div>
          {workerStatus && (
            <div className={`worker-badge ${workerStatus}`}>
              <span className="dot" />
              {workerStatus === "online" ? "Video Worker Online" : "Cloud Mode — Local Video Worker Offline"}
            </div>
          )}
          {err && <div className="error">{err}</div>}
          <button className="btn primary" disabled={busy} type="submit">
            {busy ? "Processing..." : mode === "file" ? "Upload & Process" : "Fetch YouTube & Process"}
          </button>
        </div>
      </form>
    </div>
  );
}
