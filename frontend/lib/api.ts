const raw = process.env.NEXT_PUBLIC_API_URL?.trim().replace(/\/+$/, "") ?? "";

/** Адрес бэкенда или null, если переменная не задана или испорчена. */
export const API_URL: string | null = /^https?:\/\/[^/\s]+$/.test(raw) ? raw : null;

/** http → ws, https → wss */
export const wsUrl = (path: string) => (API_URL ? API_URL.replace(/^http/, "ws") + path : null);
