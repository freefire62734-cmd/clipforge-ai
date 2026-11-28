"use client";
import { Video } from "@/lib/types";

function fmtBytes(n: number) {
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

export default function HistoryTable({ videos, onSelect, selectedId }: { videos: Video[]; onSelect: (id: string) => void; selectedId?: string | null }) {
  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h2>Processing History</h2>
          <p className="muted">Your recent uploads and processing status.</p>
        </div>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>File</th><th>Status</th><th>Progress</th><th>Clips</th><th>Size</th><th>Style</th><th>Created</th>
            </tr>
          </thead>
          <tbody>
            {videos.map((v) => (
              <tr key={v.id} className={selectedId === v.id ? "selected" : ""} onClick={() => onSelect(v.id)}>
                <td><div className="file-cell"><span className="dot"/> {v.original_filename}</div></td>
                <td><span className={`status ${v.status}`}>{v.status}</span></td>
                <td style={{ minWidth: 160 }}>
                  <div className="progress"><div className="bar" style={{ width: `${v.progress}%` }} /></div>
                  <div className="muted small">{v.progress}%</div>
                </td>
                <td>{v.clips.filter(c => c.status === "ready").length}/{v.clips.length}</td>
                <td>{fmtBytes(v.size_bytes)}</td>
                <td>{v.subtitle_style}</td>
                <td className="muted small">{new Date(v.created_at).toLocaleString()}</td>
              </tr>
            ))}
            {videos.length === 0 && (
              <tr><td colSpan={7} className="muted">No videos yet. Upload one to start.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
