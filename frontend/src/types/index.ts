export interface Account {
  id: string;
  name: string;
  role_id: 'admin' | 'operator' | 'viewer' | 'member';
}
export interface Camera {
  id: string;
  name: string;
  source_type: string;
  source: string;
  width: number;
  height: number;
  capture_fps: number;
  inference_fps: number;
  enabled: boolean;
  access_point_id: string | null;
  priority: number;
  reconnect_timeout: number;
  status: string;
  capture_fps_actual: number;
  inference_fps_actual: number;
  inference_latency_ms: number;
  dropped_frames: number;
  errors: number;
  queue_size: number;
  verification_state: string;
  error: string | null;
}
export interface User extends Account {
  identifier: string;
  enrolled: boolean;
  consent: boolean;
  active: boolean;
}
export interface Point {
  kind: string;
  sensor: string;
  id: string;
  name: string;
  zone_id: string | null;
  enabled: boolean;
  state: string;
  unlock_seconds: number;
  remaining_seconds: number;
  connected: boolean;
  simulated: boolean;
}
export interface AccessEvent {
  id: string;
  user_name: string | null;
  camera_id: string | null;
  access_point_id: string;
  point_name: string;
  result: string;
  reason: string;
  method: string;
  created_at: string;
  simulated: boolean;
}
export interface EventPage {
  items: AccessEvent[];
  total: number;
  page: number;
  limit: number;
}
export interface Permission {
  id: string;
  user_id: string | null;
  user_name: string | null;
  group_id: string | null;
  access_point_id: string;
  point_name: string;
  expires_at: string | null;
  valid_from: string | null;
  schedule_id: string | null;
}
export interface Session {
  id: string;
  state: string;
  reason: string;
  finished_at: string | null;
  simulated: boolean;
  face_match: boolean | number | null;
  similarity: number | null;
  liveness: string;
  model_id: string | null;
  liveness_score: number | null;
  liveness_reason: string | null;
  liveness_model: string | null;
  consecutive_live: number;
}
export interface System {
  mode: 'demo' | 'production';
  cpu_percent: number;
  ram_percent: number;
  process_ram_mb: number;
  ram_used_mb: number;
  ram_total_mb: number;
  gpu: {
    available: boolean;
    utilization: number | null;
    name: string | null;
    vram_used_mb: number | null;
    vram_total_mb: number | null;
  };
  uptime_seconds: number;
  inference_latency_ms: number;
  end_to_end_latency_ms: number;
  active_sessions: number;
  vision_ready: boolean;
  vision_error: string | null;
  liveness?: { available: boolean; provider: string; error: string | null; threshold?: number };
  history: { time: number; cpu: number; ram_mb: number; latency_ms: number }[];
  cameras: Camera[];
}
export interface Statistics {
  users: number;
  points: number;
  active_points: number;
  events: { total: number; granted: number };
  hourly: { hour: string; count: number; granted: number }[];
}
