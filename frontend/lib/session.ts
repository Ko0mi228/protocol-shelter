import type { Session } from "./types";

// Место игрока хранится в браузере сутки: столько же живёт комната на сервере.
const KEY = "shelter.sessions";
const NAME_KEY = "shelter.name";
const TTL = 24 * 3600 * 1000;

type Stored = Session & { at: number };
let memory: Stored[] = [];

function read(): Stored[] {
  try {
    const list: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    if (Array.isArray(list)) memory = list as Stored[];
  } catch {
    // хранилище запрещено или испорчено: место доживёт до перезагрузки
  }
  return memory.filter((s) => s && typeof s.token === "string" && Date.now() - s.at < TTL);
}

function write(list: Stored[]) {
  memory = list;
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    // см. read()
  }
}

export const listSessions = (): Session[] => read().sort((a, b) => b.at - a.at);
export const getSession = (code: string): Session | null => read().find((s) => s.code === code) ?? null;
export const forgetSession = (code: string) => write(read().filter((s) => s.code !== code));
export const saveSession = (session: Session) =>
  write([{ ...session, at: Date.now() }, ...read().filter((s) => s.code !== session.code)]);

export function savedName(): string {
  try {
    return localStorage.getItem(NAME_KEY) ?? "";
  } catch {
    return "";
  }
}

export function saveName(name: string) {
  try {
    localStorage.setItem(NAME_KEY, name);
  } catch {
    // имя просто придётся ввести ещё раз
  }
}
