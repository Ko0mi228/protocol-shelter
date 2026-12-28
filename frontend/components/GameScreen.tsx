"use client";

import { useState } from "react";
import { useI18n } from "@/lib/i18n";
import type { CardTexts, Game, RoomState } from "@/lib/types";
import { MyCharacter } from "./MyCharacter";
import { Table } from "./Table";
import { WorldPanel } from "./WorldPanel";

type Props = {
  state: RoomState;
  game: Game;
  cards: CardTexts;
  act: (action: string, fields?: object) => Promise<string | null>;
};

const TABS = [
  ["bunker", "tabBunker"],
  ["me", "tabMe"],
  ["table", "tabTable"],
] as const;

export function GameScreen({ state, game, cards, act }: Props) {
  const { t, error } = useI18n();
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("bunker");
  const [notice, setNotice] = useState("");
  const isHost = state.you === state.hostId;
  const mine = game.characters[state.you];

  const run = async (action: string) => {
    const problem = await act(action);
    setNotice(problem ? error(problem) : "");
  };

  return (
    <main className="game">
      <section className="stage">
        <p>{t(isHost ? "introHost" : "introGuest")}</p>
        <p className="muted">{t("roundsSoon")}</p>
        {isHost && (
          <div className="player-actions">
            <button type="button" className="button quiet" onClick={() => run("reroll_world")}>
              {t("rerollWorld")}
            </button>
            <button type="button" className="button quiet" onClick={() => run("back_to_lobby")}>
              {t("backToLobby")}
            </button>
          </div>
        )}
        {state.hostClaimable && (
          <button type="button" className="button" onClick={() => run("claim_host")}>
            {t("claimHost")}
          </button>
        )}
      </section>

      <div className="panel panel-me" data-active={tab === "me"}>
        {mine && <MyCharacter character={mine} texts={cards} />}
      </div>
      <div className="panel panel-bunker" data-active={tab === "bunker"}>
        <WorldPanel world={game.world} seats={state.capacity} texts={cards} />
      </div>
      <div className="panel panel-table" data-active={tab === "table"}>
        <Table state={state} game={game} texts={cards} />
      </div>

      <nav className="tabs">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-current={tab === key ? "page" : undefined}
            onClick={() => {
              setTab(key);
              window.scrollTo(0, 0);
            }}
          >
            {t(label)}
          </button>
        ))}
      </nav>
      <p className="toast" role="status" data-show={notice !== ""} onClick={() => setNotice("")}>
        {notice}
      </p>
    </main>
  );
}
