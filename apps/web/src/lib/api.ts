// Typed API client. All requests go same-origin to /api/v1 (proxied by Next to FastAPI).

export class ApiError extends Error {
  status: number;
  code: string;
  fields?: { loc: (string | number)[]; msg: string }[];
  constructor(status: number, code: string, message: string, fields?: ApiError["fields"]) {
    super(message);
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

const KEY_STORAGE = "veridrift.accessKey";

export function getAccessKey(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(KEY_STORAGE);
}

export function setAccessKey(key: string | null) {
  if (typeof window === "undefined") return;
  if (key) window.sessionStorage.setItem(KEY_STORAGE, key);
  else window.sessionStorage.removeItem(KEY_STORAGE);
}

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = 30000): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const key = getAccessKey();
  if (key) headers.set("X-Veridrift-Key", key);
  try {
    const res = await fetch(`/api/v1${path}`, { ...init, headers, signal: ctrl.signal, cache: "no-store" });
    const text = await res.text();
    let body: unknown = null;
    try {
      body = text ? JSON.parse(text) : null;
    } catch {
      body = null;
    }
    if (!res.ok) {
      const err = (body as { error?: { code?: string; message?: string; fields?: ApiError["fields"] } } | null)?.error;
      throw new ApiError(res.status, err?.code ?? `http_${res.status}`, err?.message ?? (res.status >= 500 ? "The research service is unavailable." : "Request failed."), err?.fields);
    }
    return body as T;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (e instanceof DOMException && e.name === "AbortError") throw new ApiError(0, "timeout", "The request timed out.");
    throw new ApiError(0, "network", "Cannot reach the research service. Is the API running?");
  } finally {
    clearTimeout(timer);
  }
}

export const api = {
  get: <T,>(path: string, timeoutMs?: number) => request<T>(path, {}, timeoutMs),
  post: <T,>(path: string, body?: unknown, timeoutMs?: number) =>
    request<T>(path, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body ?? {}) }, timeoutMs),
};
