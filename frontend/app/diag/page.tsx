"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { API_URL, wsUrl } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { messages, type MessageKey } from "@/lib/messages";

type State = "wait" | "ok" | "fail" | "skip";
type Check = { state: State; note?: MessageKey; ms?: number; sec?: number };
type Checks = { address: Check; http: Check; db: Check; ws: Check; hold: Check };

const WAIT: Checks = {
  address: { state: "wait" },
  http: { state: "wait" },
  db: { state: "wait" },
  ws: { state: "wait" },
  hold: { state: "wait" },
};
const SKIP: Check = { state: "skip" };
const PING_EVERY = 5000;
const OPEN_TIMEOUT = 10000;

const dbMessage = (code: unknown): MessageKey => {
  const key = `db_${code}`;
  return key in messages.ru ? (key as MessageKey) : "db_database_error";
};

export default function DiagPage() {
  const { t } = useI18n();
  const [checks, setChecks] = useState<Checks>(WAIT);
  const [run, setRun] = useState(0);

  useEffect(() => {
    let live = true;
    let socket: WebSocket | null = null;
    let pinger: ReturnType<typeof setInterval> | undefined;
    let opening: ReturnType<typeof setTimeout> | undefined;
    const set = (patch: Partial<Checks>) => live && setChecks((old) => ({ ...old, ...patch }));

    setChecks(WAIT);

    const mixed = API_URL?.startsWith("http://") && location.protocol === "https:";
    if (!API_URL || mixed) {
      set({
        address: { state: "fail", note: mixed ? "mixed" : "noUrl" },
        http: SKIP,
        db: SKIP,
        ws: SKIP,
        hold: SKIP,
      });
      return;
    }
    set({ address: { state: "ok" } });

    const started = performance.now();
    fetch(`${API_URL}/health`, { cache: "no-store", signal: AbortSignal.timeout(OPEN_TIMEOUT) })
      .then(async (response) => {
        const body: { database?: string } = await response.json();
        set({
          http: { state: "ok", ms: performance.now() - started },
          db:
            body.database === "ok"
              ? { state: "ok" }
              : { state: "fail", note: dbMessage(body.database) },
        });
      })
      .catch(() => set({ http: { state: "fail", note: "httpFail" }, db: SKIP }));

    let openedAt = 0;
    socket = new WebSocket(wsUrl("/ws/diag")!);
    const ws = socket;
    opening = setTimeout(() => ws.close(), OPEN_TIMEOUT);
    const ping = () => ws.send(JSON.stringify({ type: "ping", id: performance.now() }));

    ws.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.type === "hello") {
        clearTimeout(opening);
        openedAt = performance.now();
        ping();
        pinger = setInterval(ping, PING_EVERY);
      } else if (message.type === "pong") {
        const now = performance.now();
        set({
          ws: { state: "ok", ms: now - message.id },
          hold: { state: "ok", sec: (now - openedAt) / 1000 },
        });
      }
    };
    ws.onclose = () => {
      clearTimeout(opening);
      clearInterval(pinger);
      if (openedAt) {
        set({ hold: { state: "fail", note: "wsLost", sec: (performance.now() - openedAt) / 1000 } });
      } else {
        set({ ws: { state: "fail", note: "wsFail" }, hold: SKIP });
      }
    };

    return () => {
      live = false;
      clearTimeout(opening);
      clearInterval(pinger);
      socket?.close();
    };
  }, [run]);

  const describe = (check: Check) => {
    if (check.state === "wait") return t("waiting");
    if (check.state === "skip") return t("skipped");
    const parts = [t(check.note ?? "ok")];
    if (check.ms !== undefined) parts.push(`${t("ping")} ${Math.round(check.ms)} ${t("ms")}`);
    const text = parts.join(", ");
    return check.sec === undefined ? text : `${text}${check.note ? " " : ", "}${Math.round(check.sec)} ${t("sec")}`;
  };

  const rows: [keyof Checks, MessageKey][] = [
    ["address", "diagAddress"],
    ["http", "diagHttp"],
    ["db", "diagDb"],
    ["ws", "diagWs"],
    ["hold", "diagHold"],
  ];

  return (
    <main className="page">
      <h1>{t("diagTitle")}</h1>
      {API_URL && <p className="muted address">{API_URL}</p>}
      <ul className="checks">
        {rows.map(([key, label]) => (
          <li key={key} data-check={key} data-state={checks[key].state}>
            <span className="lamp" aria-hidden="true" />
            <div>
              <strong>{t(label)}</strong>
              <span>{describe(checks[key])}</span>
            </div>
          </li>
        ))}
      </ul>
      <p className="muted">{t("diagHoldHint")}</p>
      <div className="actions">
        <button type="button" className="button" onClick={() => setRun((n) => n + 1)}>
          {t("again")}
        </button>
        <Link href="/">{t("back")}</Link>
      </div>
    </main>
  );
}
