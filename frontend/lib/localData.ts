import { DashboardStats, User, Video } from "./types";

const DATA_KEY = "clipforge.data.v1:";

function key(userId: string): string {
  return `${DATA_KEY}${userId}`;
}

function uid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID().replace(/-/g, "");
  }
  return `${Date.now().toString(16)}${Math.random().toString(16).slice(2)}`.padEnd(32, "0").slice(0, 32);
}

export function loadVideos(userId: string): Video[] {
  if (typeof window === "undefined" || !userId) return [];
  try {
    const raw = window.localStorage.getItem(key(userId));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as Video[]) : [];
  } catch {
    return [];
  }
}

export function saveVideos(userId: string, videos: Video[]): void {
  if (typeof window === "undefined" || !userId) return;
  try {
    window.localStorage.setItem(key(userId), JSON.stringify(videos));
  } catch {}
}

export function mergeVideos(local: Video[], remote: Video[]): Video[] {
  const byId = new Map<string, Video>();
  for (const video of local) byId.set(video.id, video);
  for (const video of remote) byId.set(video.id, video);
  return Array.from(byId.values()).sort((a, b) => b.created_at.localeCompare(a.created_at));
}

export function deriveStats(videos: Video[], user: User): DashboardStats {
  const plan = user.plan === "pro" ? "pro" : "free";
  const totalVideos = videos.length;
  const totalClips = videos.reduce((sum, video) => sum + (video.clips?.length || 0), 0);
  const activeStatuses = ["queued", "downloading", "validating", "transcribing", "analyzing", "rendering"];
  return {
    total_videos: totalVideos,
    total_clips: totalClips,
    processing_videos: videos.filter((v) => activeStatuses.includes(v.status)).length,
    completed_videos: videos.filter((v) => v.status === "completed").length,
    failed_videos: videos.filter((v) => v.status === "failed").length,
    plan,
    uploads_used: totalVideos,
    uploads_limit: plan === "free" ? 3 : null,
    clips_used: totalClips,
    clips_limit: plan === "free" ? 5 : null,
    pro_monthly_price_inr: 2000,
  };
}

function baseVideo(user: User, subtitleStyle: string, subtitleLanguage: string): Video {
  const now = new Date().toISOString();
  return {
    id: uid(),
    user_id: user.id,
    original_filename: "",
    source_url: null,
    mime_type: "video/mp4",
    size_bytes: 0,
    duration_seconds: null,
    status: "queued",
    progress: 0,
    error_message: null,
    subtitle_style: subtitleStyle,
    subtitle_language: subtitleLanguage,
    watermark: user.plan !== "pro",
    created_at: now,
    updated_at: now,
    clips: [],
    offline_queued: true,
  };
}

export function offlineFileVideo(user: User, file: File, subtitleStyle: string, subtitleLanguage: string): Video {
  return {
    ...baseVideo(user, subtitleStyle, subtitleLanguage),
    original_filename: file.name.slice(0, 255),
    mime_type: file.type || "video/mp4",
    size_bytes: file.size,
  };
}

export function offlineYoutubeVideo(user: User, youtubeUrl: string, subtitleStyle: string, subtitleLanguage: string): Video {
  return {
    ...baseVideo(user, subtitleStyle, subtitleLanguage),
    original_filename: "YouTube video (waiting for worker)",
    source_url: youtubeUrl,
  };
}
