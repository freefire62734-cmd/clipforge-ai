"use client";
import { Clip } from "@/lib/types";
import { api } from "@/lib/api";

export default function ClipCard({ clip }: { clip: Clip }) {
  const preview = api.clipUrl(clip.id, "preview");
  const download = api.clipUrl(clip.id, "download");
  return (
    <div className="clip-card">
      <div className="clip-top">
        <div>
          <div className="clip-title">{clip.title}</div>
          <div className="muted small">{clip.start.toFixed(1)}s - {clip.end.toFixed(1)}s · score {clip.score.toFixed(2)}</div>
        </div>
        <span className={`status ${clip.status}`}>{clip.status}</span>
      </div>
      <div className="clip-reason muted small">{clip.reason}</div>
      {clip.status === "ready" ? (
        <>
          <video className="clip-video" controls preload="metadata" src={preview} />
          <div className="row">
            <a className="btn ghost" href={preview} target="_blank" rel="noreferrer">Open Preview</a>
            <a className="btn primary" href={download}>Download MP4</a>
          </div>
        </>
      ) : (
        <div className="error small">{clip.error_message || "Clip not ready yet."}</div>
      )}
    </div>
  );
}
