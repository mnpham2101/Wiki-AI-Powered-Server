const API_BASE = '/api';
const AUTH_STORAGE_KEY = 'wiki-ai-session-user'; // same key as context/AuthContext.tsx

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export function currentUserId(): string {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY);
    return raw ? String(JSON.parse(raw).id ?? '') : '';
  } catch {
    return '';
  }
}

async function errorDetail(res: Response): Promise<string> {
  try {
    const body = await res.json();
    return typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
  } catch {
    return res.statusText;
  }
}

export async function requestRaw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (!headers.has('X-User-Id')) headers.set('X-User-Id', currentUserId());
  if (typeof init.body === 'string') headers.set('Content-Type', 'application/json');
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) throw new ApiError(res.status, `${res.status}: ${await errorDetail(res)}`);
  return res;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await requestRaw(path, init);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
