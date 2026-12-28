"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ApiError, createRoom, joinRoom } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { savedName, saveName, saveSession } from "@/lib/session";
import type { Session } from "@/lib/types";

/** Вход в комнату. Без `fixedCode` можно ввести код или создать свою. */
export function EnterForm({ fixedCode, onEnter }: { fixedCode?: string; onEnter: (s: Session) => void }) {
  const { t, error } = useI18n();
  const [name, setName] = useState("");
  const [code, setCode] = useState(fixedCode ?? "");
  const [busy, setBusy] = useState<"join" | "create" | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => setName(savedName()), []);

  const enter = async (kind: "join" | "create") => {
    if (busy) return;
    if (kind === "join" && code.length !== 6) return setProblem("code");
    setProblem(null);
    setBusy(kind);
    try {
      const session = await (kind === "join" ? joinRoom(code, name) : createRoom(name));
      saveName(name.trim());
      saveSession(session);
      onEnter(session);
    } catch (e) {
      setProblem(e instanceof ApiError ? e.code : "unknown");
      setBusy(null);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void enter("join");
  };

  return (
    <form className="enter" onSubmit={submit} noValidate>
      <label>
        {t("yourName")}
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={20}
          autoComplete="nickname"
          enterKeyHint={fixedCode ? "go" : "next"}
        />
      </label>
      {!fixedCode && (
        <label>
          {t("roomCode")}
          <input
            className="code-input"
            value={code}
            // Из вставленной ссылки берём код, из «482 913» убираем пробел
            onChange={(e) =>
              setCode((/room\/(\d{6})/.exec(e.target.value)?.[1] ?? e.target.value.replace(/\D/g, "")).slice(0, 6))
            }
            inputMode="numeric"
            autoComplete="off"
            enterKeyHint="go"
          />
        </label>
      )}
      <p className="problem" role="alert">
        {problem && (problem === "code" ? t("badCode") : error(problem))}
      </p>
      <button className="button wide" disabled={busy !== null}>
        {t(busy === "join" ? "joining" : "join")}
      </button>
      {!fixedCode && (
        <>
          <p className="or">{t("createTitle")}</p>
          <button type="button" className="button quiet wide" disabled={busy !== null} onClick={() => enter("create")}>
            {t(busy === "create" ? "creating" : "create")}
          </button>
        </>
      )}
    </form>
  );
}
