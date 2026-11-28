const DEFAULT_SITE_URL = "https://clipforge-ai.vercel.app";

export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL || DEFAULT_SITE_URL)
  .trim()
  .replace(/\/+$/, "");

export const SITE_NAME = "ClipForge AI";
export const SITE_DESCRIPTION =
  "Turn long videos and YouTube links into viral 9:16 short-form clips with accurate subtitles, word highlighting, and automatic highlight detection.";
