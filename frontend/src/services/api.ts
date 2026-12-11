export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

export function sessionSummary(row: {
  state: string;
  reason: string;
  similarity: number | null;
  face_match: boolean | number | null;
  liveness: string;
  liveness_score?: number | null;
  consecutive_live?: number;
}): string {
  const evidence =
    row.similarity == null
      ? ''
      : ` · Face ${row.face_match ? 'match' : 'mismatch'} · Cosine ${row.similarity.toFixed(3)} · Liveness ${row.liveness}`;
  const pad =
    row.liveness_score == null
      ? ''
      : ` · PAD score ${row.liveness_score.toFixed(3)} · LIVE frames ${row.consecutive_live ?? 0}`;
  return `${human(row.state)} · ${row.reason}${evidence}${pad}`;
}
export async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-FacePass-Client': 'console' },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new ApiError(
      typeof error.detail === 'string' ? error.detail : JSON.stringify(error.detail || 'Request failed'),
      response.status,
    );
  }
  return response.json() as Promise<T>;
}
export const human = (value: string) =>
  value
    .replaceAll('_', ' ')
    .toLowerCase()
    .replace(/^./, (s) => s.toUpperCase());
export const number = (value: number | null | undefined) =>
  value == null ? 'Unavailable' : value.toLocaleString(undefined, { maximumFractionDigits: 1 });
