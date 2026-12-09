// Thin fetch wrapper around the FastAPI backend.
// The JWT is kept in localStorage and sent as a Bearer token.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

const TOKEN_KEY = "qc_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public details: string[] = [],
  ) {
    super(message);
  }
}

// FastAPI error bodies come in three shapes:
//   {"detail": "text"}                                   HTTPException
//   {"detail": [{"loc": [...], "msg": "..."}]}           422 validation error
//   {"detail": {"message": "...", "errors": ["..."]}}    checkout problems
function parseError(status: number, body: unknown): ApiError {
  const detail = (body as { detail?: unknown })?.detail;
  if (typeof detail === "string") return new ApiError(status, detail);
  if (Array.isArray(detail)) {
    const msgs = detail.map((d: { loc?: (string | number)[]; msg?: string }) => {
      const field = d.loc?.filter((l) => l !== "body").join(".");
      return field ? `${field}: ${d.msg}` : String(d.msg);
    });
    return new ApiError(status, msgs[0] ?? "Invalid input", msgs);
  }
  if (detail && typeof detail === "object") {
    const d = detail as { message?: string; errors?: string[] };
    return new ApiError(status, d.message ?? "Request failed", d.errors ?? []);
  }
  return new ApiError(status, status >= 500 ? "Server error, please try again" : `Request failed (${status})`);
}

type Query = Record<string, string | number | boolean | string[] | undefined | null>;

export function buildQuery(params: Query): string {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => qs.append(key, v));
    else qs.append(key, String(value));
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

export async function api<T>(
  path: string,
  opts: { method?: string; body?: unknown; form?: Record<string, string>; query?: Query } = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let body: BodyInit | undefined;
  if (opts.form) {
    body = new URLSearchParams(opts.form);
    headers["Content-Type"] = "application/x-www-form-urlencoded";
  } else if (opts.body !== undefined) {
    body = JSON.stringify(opts.body);
    headers["Content-Type"] = "application/json";
  }

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}${opts.query ? buildQuery(opts.query) : ""}`, {
      method: opts.method ?? "GET",
      headers,
      body,
    });
  } catch {
    throw new ApiError(0, `Cannot reach the API at ${API_URL}. Is the backend running?`);
  }

  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && token) {
      setToken(null);
      window.dispatchEvent(new Event("qc:logout"));
    }
    throw parseError(res.status, data);
  }
  return data as T;
}
