export type Clip = {
  id: string;
  video_id: string;
  title: string;
  start: number;
  end: number;
  score: number;
  reason: string;
  status: "pending" | "ready" | "failed";
  error_message?: string | null;
  created_at: string;
  download_url?: string | null;
  preview_url?: string | null;
};

export type Video = {
  id: string;
  user_id: string;
  original_filename: string;
  source_url?: string | null;
  mime_type: string;
  size_bytes: number;
  duration_seconds?: number | null;
  status: string;
  progress: number;
  error_message?: string | null;
  subtitle_style: string;
  subtitle_language?: string;
  watermark: boolean;
  created_at: string;
  updated_at: string;
  clips: Clip[];
  /** True for jobs saved in the browser while the local worker is offline. */
  offline_queued?: boolean;
};

export type DashboardStats = {
  total_videos: number;
  total_clips: number;
  processing_videos: number;
  completed_videos: number;
  failed_videos: number;
  plan: "free" | "pro";
  uploads_used: number;
  uploads_limit: number | null;
  clips_used: number;
  clips_limit: number | null;
  pro_monthly_price_inr: number;
};

export type User = {
  id: string;
  email: string;
  name: string;
  plan: "free" | "pro";
  created_at: string;
};

export type PaymentProvider = {
  id: string;
  label: string;
  enabled: boolean;
  detail: string;
  manual_available?: boolean;
  checkout_available?: boolean;
};

export type Checkout = {
  order_id: string;
  provider: string;
  amount: number;
  currency: string;
  status: string;
  checkout_url: string | null;
  instructions: string;
  manual_available?: boolean;
};

export type PaymentOrder = {
  id: string;
  provider: string;
  amount: number;
  currency: string;
  status: string;
  sender_number?: string | null;
  transaction_id?: string | null;
  review_note?: string | null;
  created_at: string;
  updated_at?: string | null;
  reviewed_at?: string | null;
  paid_at: string | null;
};

export type PaymentConfig = {
  jazzcash_number: string;
  jazzcash_iban: string;
  account_title: string;
  card_checkout_url: string;
  amount: number;
  currency: string;
};

export type AdminPaymentOrder = PaymentOrder & {
  user_email: string;
  user_name: string;
  user_plan: string;
};
