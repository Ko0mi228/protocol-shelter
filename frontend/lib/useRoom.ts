"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { wsUrl } from "./api";
import { cueFor } from "./cues";
import { play } from "./sound";
import type { CardTexts, RoomState, Session } from "./types";

export type Ended = "bad_token" | "removed" | "room_gone" | "other_tab";
type Reply = (error: string | null) => void;

const ENDED: Record<number, Ended> = {
  4001: "bad_token",
  4003: "removed",
  4004: "room_gone",
  4009: "other_tab",
};
const PING_EVERY = 20000;
const PONG_WITHIN = 8000;
const REPLY_WITHIN = 8000;

/** Держит соединение с комнатой и сам восстанавливает его. Сервер всегда шлёт состояние целиком. */
export function useRoom(session: Session | null) {
  const [state, setState] = useState<RoomState | null>(null);
  const [cards, setCards] = useState<CardTexts>({});
  const [online, setOnline] = useState(false);
  const [ended, setEnded] = useState<Ended | null>(null);
  const [attempt, setAttempt] = useState(0);
  const socket = useRef<WebSocket | null>(null);
  const pending = useRef(new Map<number, Reply>());
  const nextId = useRef(1);
  const heard = useRef<RoomState | null>(null);

  const { code, token } = session ?? {};

  useEffect(() => {
    const url = wsUrl("/ws/room");
    if (!code || !token || !url) return;
    let stopped = false;
    let failures = 0;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let ping: ReturnType<typeof setInterval> | undefined;
    let pong: ReturnType<typeof setTimeout> | undefined;
    let ws: WebSocket | null = null;

    setState(null);
    setEnded(null);
    heard.current = null;

    const failPending = () => {
      pending.current.forEach((reply) => reply("connection_lost"));
      pending.current.clear();
    };

    const drop = (closeCode: number) => {
      const old = ws;
      ws = null;
      socket.current = null;
      clearInterval(ping);
      clearTimeout(pong);
      failPending();
      setOnline(false);
      if (old) {
        old.onopen = old.onmessage = old.onclose = null;
        old.close();
      }
      if (stopped) return;
      const reason = ENDED[closeCode];
      if (reason) {
        stopped = true;
        setEnded(reason);
        return;
      }
      failures += 1;
      const base = closeCode === 4029 ? 30000 : Math.min(500 * 2 ** (failures - 1), 10000);
      clearTimeout(retry);
      retry = setTimeout(connect, base * (0.75 + Math.random() / 2));
    };

    const checkAlive = () => {
      if (ws?.readyState !== WebSocket.OPEN) return;
      ws.send('{"type":"ping"}');
      clearTimeout(pong);
      pong = setTimeout(() => drop(0), PONG_WITHIN);
    };

    function connect() {
      clearTimeout(retry);
      const current = new WebSocket(url!);
      ws = current;
      // Соединение может зависнуть и до открытия
      pong = setTimeout(() => drop(0), 12000);
      current.onopen = () => current.send(JSON.stringify({ type: "auth", code, token }));
      current.onclose = (event) => drop(event.code);
      current.onmessage = (event) => {
        clearTimeout(pong);
        const message = JSON.parse(event.data);
        if (message.type === "cards") {
          setCards((old) => ({ ...old, ...message.cards }));
        } else if (message.type === "state") {
          const resumed = socket.current !== current;
          if (resumed) {
            socket.current = current;
            failures = 0;
            ping = setInterval(checkAlive, PING_EVERY);
            setOnline(true);
          }
          // После обрыва связи тоже молчим: игрок и так увидит, что пропустил
          const cue = resumed ? null : cueFor(heard.current, message.state);
          if (cue) play(cue);
          heard.current = message.state;
          setState(message.state);
        } else if (message.type === "ack" || message.type === "error") {
          pending.current.get(message.id)?.(message.type === "ack" ? null : message.code);
          pending.current.delete(message.id);
        }
      };
    }

    // Телефон проснулся или сеть вернулась: не ждём таймера
    const wake = () => {
      if (stopped || document.visibilityState === "hidden") return;
      if (ws) checkAlive();
      else connect();
    };

    connect();
    document.addEventListener("visibilitychange", wake);
    window.addEventListener("online", wake);
    window.addEventListener("pageshow", wake);
    return () => {
      stopped = true;
      clearTimeout(retry);
      document.removeEventListener("visibilitychange", wake);
      window.removeEventListener("online", wake);
      window.removeEventListener("pageshow", wake);
      drop(0);
    };
  }, [code, token, attempt]);

  /** null при успехе, иначе код ошибки. */
  const act = useCallback((action: string, fields: object = {}) => {
    return new Promise<string | null>((resolve) => {
      const ws = socket.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) return resolve("connection_lost");
      const id = nextId.current++;
      const timer = setTimeout(() => {
        pending.current.delete(id);
        resolve("connection_lost");
      }, REPLY_WITHIN);
      pending.current.set(id, (error) => {
        clearTimeout(timer);
        resolve(error);
      });
      ws.send(JSON.stringify({ type: "action", id, action, ...fields }));
    });
  }, []);

  const reopen = useCallback(() => setAttempt((n) => n + 1), []);
  return { state, cards, online, ended, act, reopen };
}
