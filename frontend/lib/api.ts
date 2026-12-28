import type { Session } from "./types";

const raw = process.env.NEXT_PUBLIC_API_URL?.trim().replace(/\/+$/, "") ?? "";

/** Адрес бэкенда или null, если переменная не задана или испорчена. */
export const API_URL: string | null = /^https?:\/\/[^/\s]+$/.test(raw) ? raw : null;

/** http → ws, https → wss */
export const wsUrl = (path: string) => (API_URL ? API_URL.replace(/^http/, "ws") + path : null);

export class ApiError extends Error {
  constructor(
    readonly code: string,
    readonly retryAfter = 0,
  ) {
    super(code);
  }
}

async function post(path: string, body: object): Promise<Session> {
  if (!API_URL) throw new ApiError("no_server");
  let response: Response;
  let data: Session & { error?: string; retryAfter?: number };
  try {
    response = await fetch(API_URL + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(15000),
    });
    data = await response.json();
  } catch {
    throw new ApiError("no_server");
  }
  if (!response.ok) throw new ApiError(data.error ?? "no_server", data.retryAfter);
  return data;
}

export const createRoom = (name: string) => post("/api/rooms", { name });
export const joinRoom = (code: string, name: string) => post("/api/join", { code, name });
