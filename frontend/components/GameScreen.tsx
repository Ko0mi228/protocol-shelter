"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/lib/i18n";
import type { CardTexts, Game, RoomState } from "@/lib/types";
import { Chronicle } from "./Chronicle";
import { MyCharacter } from "./MyCharacter";
import { Powers } from "./Powers";
import { StagePanel } from "./StagePanel";
import { Story } from "./Story";
import { Table } from "./Table";
import { WorldPanel } from "./WorldPanel";

type Props = {
  state: RoomState;
  game: Game;
  cards: CardTexts;
  act: (action: string, fields?: object) => Promise<string | null>;
};

const TABS = [
  ["story", "tabStory"],
  ["bunker", "tabBunker"],
  ["me", "tabMe"],
  ["table", "tabTable"],
] as const;
type Tab = (typeof TABS)[number][0];

export function GameScreen({ state, game, cards, act }: Props) {
  const { t, error } = useI18n();
  const [tab, setTab] = useState<Tab>("bunker");
  const [notice, setNotice] = useState("");
  const mine = game.characters[state.you];
  const name = (id: string) => state.players.find((p) => p.id === id)?.name ?? "?";
  const myTurn = game.stage === "reveal" && game.turns[0] === state.you;

  const hasStory = game.epilogue !== null;

  // Подсказываем нужную вкладку, когда начинается этап. Дальше игрок листает сам
  useEffect(() => {
    if (myTurn) setTab("me");
    else if (state.phase === "final" && hasStory) setTab("story");
    else if (state.phase !== "intro") setTab("table");
  }, [myTurn, state.phase, game.round, hasStory]);

  const run = async (action: string, fields?: object) => {
    const problem = await act(action, fields);
    setNotice(problem ? error(problem) : "");
    return problem;
  };

  return (
    <main className="game" data-phase={state.phase}>
      <StagePanel state={state} game={game} texts={cards} run={run} />

      {game.epilogue && (
        <div className="panel panel-story" data-active={tab === "story"}>
          <Story
            epilogue={game.epilogue}
            name={name}
            isHost={state.you === state.hostId}
            onNext={() => run("next", { step: game.step })}
          />
        </div>
      )}
      <div className="panel panel-me" data-active={tab === "me"}>
        {mine && (
          <MyCharacter
            character={mine}
            loot={game.loot[state.you] ?? []}
            texts={cards}
            canOpen={myTurn && game.cardsToOpen > 0}
            mustOpen={game.mustOpen}
            onOpen={(category) => run("reveal", { category })}
          />
        )}
        {mine && <Powers game={game} texts={cards} run={run} name={name} />}
      </div>
      <div className="panel panel-bunker" data-active={tab === "bunker"}>
        <WorldPanel world={game.world} seats={state.capacity} texts={cards} />
      </div>
      <div className="panel panel-table" data-active={tab === "table"}>
        <Table state={state} game={game} texts={cards} run={run} />
        <Chronicle game={game} texts={cards} name={name} />
      </div>

      <nav className="tabs">
        {TABS.filter(([key]) => key !== "story" || hasStory).map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-current={tab === key ? "page" : undefined}
            onClick={() => setTab(key)}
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
