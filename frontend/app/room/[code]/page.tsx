"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { EnterForm } from "@/components/EnterForm";
import { GameScreen } from "@/components/GameScreen";
import { Lobby } from "@/components/Lobby";
import { API_URL } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { forgetSession, getSession } from "@/lib/session";
import type { Session } from "@/lib/types";
import { useRoom } from "@/lib/useRoom";

export default function RoomPage() {
  const { t } = useI18n();
  const router = useRouter();
  const { code } = useParams<{ code: string }>();
  // undefined = браузер ещё не прочитал сохранённое место
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const { state, cards, online, ended, act, reopen } = useRoom(session ?? null);
  const leaving = useRef(false);
  const inGame = useRef(false);

  useEffect(() => setSession(getSession(code)), [code]);
  useEffect(() => {
    if (state) inGame.current = state.game !== null;
  }, [state]);
  useEffect(() => {
    // Удаление посреди партии ведущий может отменить, поэтому место пока помним
    const mayReturn = ended === "other_tab" || (ended === "removed" && inGame.current);
    if (ended && !mayReturn) forgetSession(code);
    if (ended === "bad_token") setSession(null);
  }, [ended, code]);

  if (session === undefined) return <main className="page" />;

  if (!API_URL) {
    return (
      <main className="page">
        <p className="problem">{t("noServer")}</p>
      </main>
    );
  }

  if (session === null) {
    return (
      <main className="page">
        <h1>{t("joinTitle", { code })}</h1>
        {/* Место пропало, пока игрок был без связи: например, его убрал ведущий */}
        <p className="lead" role="status">
          {t(ended === "bad_token" ? "seatLost" : "joinLead")}
        </p>
        <EnterForm fixedCode={code} onEnter={setSession} />
      </main>
    );
  }

  if (ended && ended !== "bad_token") {
    if (leaving.current) return <main className="page" />;
    const title = { removed: "endedRemoved", room_gone: "endedGone", other_tab: "endedTab" } as const;
    return (
      <main className="page">
        <h1>{t(title[ended])}</h1>
        <div className="actions">
          {(ended === "other_tab" || (ended === "removed" && inGame.current)) && (
            <button type="button" className="button" onClick={reopen}>
              {t(ended === "other_tab" ? "playHere" : "tryReturn")}
            </button>
          )}
          <Link href="/">{t("back")}</Link>
        </div>
      </main>
    );
  }

  if (!state) {
    return (
      <main className="page">
        <p className="lead" role="status">
          {t("connecting")}
        </p>
        <Link href="/">{t("back")}</Link>
      </main>
    );
  }

  return (
    <>
      {!online && (
        <p className="banner" role="status">
          {t("reconnecting")}
        </p>
      )}
      {state.game ? (
        <GameScreen state={state} game={state.game} cards={cards} act={act} />
      ) : (
        <Lobby
          state={state}
          act={act}
          onLeave={() => {
            leaving.current = true;
            forgetSession(code);
            router.replace("/");
          }}
        />
      )}
    </>
  );
}
