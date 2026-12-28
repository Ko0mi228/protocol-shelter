"use client";

import { useState } from "react";
import { useI18n } from "@/lib/i18n";
import type { RoomState } from "@/lib/types";
import { SeatGauge } from "./SeatGauge";
import { SettingsPanel } from "./SettingsPanel";

type Act = (action: string, fields?: object) => Promise<string | null>;
type Props = { state: RoomState; act: Act; onLeave: () => void };

export function Lobby({ state, act, onLeave }: Props) {
  const { t, count, error } = useI18n();
  const [notice, setNotice] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [leaving, setLeaving] = useState(false);
  const isHost = state.you === state.hostId;
  const enough = state.players.length >= 4;

  const run = async (action: string, fields?: object) => {
    const problem = await act(action, fields);
    setNotice(problem ? error(problem) : "");
    return problem;
  };

  const invite = async () => {
    const url = `${location.origin}/room/${state.code}`;
    // На телефоне системное меню удобнее, на компьютере обычно нужен буфер
    if (navigator.share && matchMedia("(pointer: coarse)").matches) {
      try {
        await navigator.share({ title: t("title"), url });
      } catch {
        // игрок закрыл меню
      }
      return;
    }
    try {
      await navigator.clipboard.writeText(url);
      setNotice(t("copied"));
    } catch {
      setNotice(t("copyFailed"));
    }
  };

  return (
    <main className="page lobby">
      <section className="room-code">
        <h1>
          <span className="sr-only">{t("roomCode")} </span>
          <span>{state.code.slice(0, 3)}</span> <span>{state.code.slice(3)}</span>
        </h1>
        <button type="button" className="button" onClick={invite}>
          {t("share")}
        </button>
      </section>

      <SeatGauge people={state.players.length} seats={state.capacity} />

      <section>
        <h2>
          {t("players")} <span className="muted">{state.players.length}/12</span>
        </h2>
        {state.hostClaimable && (
          <button type="button" className="button wide claim" onClick={() => run("claim_host")}>
            {t("claimHost")}
          </button>
        )}
        <ul className="players">
          {state.players.map((player) => (
            <li key={player.id} data-online={player.online}>
              <div className="player">
                <span className="lamp" aria-hidden="true" />
                <span className="player-name">{player.name}</span>
                {player.id === state.you && <span className="tag">{t("you")}</span>}
                {player.id === state.hostId && <span className="tag host">{t("host")}</span>}
                {!player.online && <span className="tag">{t("offline")}</span>}
                {isHost && player.id !== state.you && (
                  <button
                    type="button"
                    className="more"
                    aria-label={t("manage", { name: player.name })}
                    aria-expanded={open === player.id}
                    onClick={() => setOpen(open === player.id ? null : player.id)}
                  >
                    ⋯
                  </button>
                )}
              </div>
              {open === player.id && isHost && (
                <div className="player-actions">
                  <button
                    type="button"
                    className="button quiet"
                    onClick={() => run("transfer_host", { player: player.id }).then(() => setOpen(null))}
                  >
                    {t("makeHost")}
                  </button>
                  <button
                    type="button"
                    className="button danger"
                    onClick={() => run("kick", { player: player.id }).then(() => setOpen(null))}
                  >
                    {t("kick")}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>

      <SettingsPanel state={state} send={(settings) => run("set_settings", { settings })} />

      <footer className="lobby-foot">
        {isHost && (
          <button
            type="button"
            className="button wide"
            disabled={!enough || state.capacity >= state.players.length}
            onClick={() => run("start")}
          >
            {t("start")}
          </button>
        )}
        {!enough ? (
          <p className="muted">{`${t("startNeed")}. ${count("players", state.players.length)}.`}</p>
        ) : (
          !isHost && <p className="muted">{t("waitHost")}</p>
        )}
        {leaving ? (
          <div className="player-actions">
            <button
              type="button"
              className="button danger"
              onClick={() => run("leave").then((problem) => !problem && onLeave())}
            >
              {t("leaveSure")}
            </button>
            <button type="button" className="button quiet" onClick={() => setLeaving(false)}>
              {t("stay")}
            </button>
          </div>
        ) : (
          <button type="button" className="link" onClick={() => setLeaving(true)}>
            {t("leave")}
          </button>
        )}
      </footer>
      <p className="toast" role="status" data-show={notice !== ""} onClick={() => setNotice("")}>
        {notice}
      </p>
    </main>
  );
}
