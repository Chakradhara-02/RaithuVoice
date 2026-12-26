import type { DeviceSession, Expense, ExpenseInput, Language, Pairing, WorkspaceData } from "./farm";

export const API_VERSION = "/api/v1";

export function apiDetail(body: unknown): string | undefined {
  if (!body || typeof body !== "object") return;
  if ("error" in body) return apiDetail(body.error);
  if (!("detail" in body)) return;
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail)) return body.detail[0]?.msg;
}

export class ApiError extends Error {
  constructor(public readonly status: number, message: string, public readonly requestId: string | null, public readonly retryAfter: number = 0) {
    super(message);
    this.name = "ApiError";
  }
}

export function jsonRequest(method: "POST" | "PUT", body: object): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export function createApi(origin = "", token?: string) {
  const root = origin.replace(/\/+$/, "");
  function fetchRaw(path: string, options?: RequestInit, prefix = API_VERSION): Promise<Response> {
    const headers = new Headers(options?.headers);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return fetch(root + prefix + path, { ...options, headers });
  }
  async function request<T>(path: string, options?: RequestInit, prefix = API_VERSION, timeoutMs = 15_000): Promise<T> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetchRaw(path, { ...options, signal: options?.signal ?? controller.signal }, prefix);
      const body = response.status === 204 ? undefined : await response.json().catch(() => undefined);
      const retry = response.headers.get("Retry-After");
      const seconds = retry && /^\d+$/.test(retry) ? Number(retry)
        : retry ? Math.max(0, Math.ceil((Date.parse(retry) - Date.now()) / 1000)) : 0;
      if (!response.ok) throw new ApiError(response.status, apiDetail(body) ?? `Request failed (HTTP ${response.status}).`, response.headers.get("X-Request-ID"), seconds || 0);
      return body as T;
    } catch (error) {
      if (controller.signal.aborted) throw new ApiError(0, "The connection timed out. Try again.", null);
      if (error instanceof TypeError && !options?.signal?.aborted) {
        throw new ApiError(0, "Could not reach RaithuVoice. Check your connection and try again.", null);
      }
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }
  return {
    fetchRaw, request,
    // The legacy endpoint can see an existing /api/farm-scoped browser cookie and upgrade it.
    openBrowserSession: () => request<void>("/farm/session", { method: "POST" }, "/api"),
    workspace: () => request<WorkspaceData>("/farm/workspace"),
    createExpense: (body: ExpenseInput, requestId: string) => request<Expense>("/farm/expenses", {
      method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": requestId },
      body: JSON.stringify(body),
    }),
    pair: () => request<Pairing>("/auth/mobile/pairings", { method: "POST" }),
    exchange: (code: string) => request<DeviceSession>("/auth/mobile/sessions", jsonRequest("POST", { code })),
    unlink: () => request<void>("/auth/mobile/sessions/current", { method: "DELETE" }),
    language: () => request<{ language: Language }>("/farm/language-preference"),
    saveLanguage: (language: Language) => request<{ language: Language }>("/farm/language-preference", jsonRequest("PUT", { language })),
  };
}

export const webApi = createApi();
