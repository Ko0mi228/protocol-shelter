"use client";

import { useState } from "react";
import { describeCard } from "@/lib/cardText";
import { useI18n } from "@/lib/i18n";
import { CATEGORIES, type CardTexts, type Game, type RoomState } from "@/lib/types";

type Run = (action: string, fields?: object) => Promise<unknown>;

/** Что известно всем. Свои закрытые карты здесь тоже не показываем: на стол часто смотрят вместе. */
export function Table({ state, game, texts, run }: { state: RoomState; game: Game; texts: CardTexts; run: Run }) {
  const i18n = useI18n();
  const { t, local } = i18n;
  const [managed, setManaged] = useState<string | null>(null);
  const canManage = state.you === state.hostId && state.phase === "round";
  return (
    <>
      <h2>{t("table")}</h2>
      <ul className="seats">
        {game.order.map((id, seat) => {
          const player = state.players.find((p) => p.id === id);
          if (!player) return null;
          const character = game.characters[player.id];
          const open = CATEGORIES.filter((category) => character?.[category]?.open);
          const removed = game.removed.includes(player.id);
          const out = removed || game.exiled.includes(player.id);
          const speaking = game.stage === "reveal" && game.turns[0] === player.id;
          return (
            <li
              key={player.id}
              className="seat"
              data-online={player.online}
              data-out={out}
              data-speaking={speaking}
            >
              <div className="player">
                <span className="lamp" aria-hidden="true" />
                <span className="player-name">
                  {seat + 1}. {player.name}
                </span>
                {player.id === state.you && <span className="tag">{t("you")}</span>}
                {player.id === state.hostId && <span className="tag host">{t("host")}</span>}
                {speaking && <span className="tag host">{t("speakingTag")}</span>}
                {game.vote?.voted.includes(player.id) && <span className="tag">{t("votedTag")}</span>}
                {!out && game.effects.shields.includes(id) && <span className="tag">{t("tag_shield")}</span>}
                {!out && game.effects.muted.includes(id) && <span className="tag">{t("tag_muted")}</span>}
                {!out && game.effects.extra[id] && (
                  <span className="tag">{t("tag_extra", { n: game.effects.extra[id] + 1 })}</span>
                )}
                {!out && game.effects.minus[id] && (
                  <span className="tag">{t("tag_minus", { n: game.effects.minus[id] })}</span>
                )}
                {out && <span className="tag">{t(removed ? "removedTag" : "exiledTag")}</span>}
                {!player.online && !removed && <span className="tag">{t("offline")}</span>}
                {canManage && player.id !== state.you && !removed && (
                  <button
                    type="button"
                    className="more"
                    aria-label={t("manage", { name: player.name })}
                    aria-expanded={managed === player.id}
                    onClick={() => setManaged(managed === player.id ? null : player.id)}
                  >
                    ⋯
                  </button>
                )}
              </div>
              {canManage && managed === player.id && (
                <div className="player-actions">
                  <button
                    type="button"
                    className="button quiet"
                    onClick={() => run("transfer_host", { player: player.id }).then(() => setManaged(null))}
                  >
                    {t("makeHost")}
                  </button>
                  <button
                    type="button"
                    className="button danger"
                    onClick={() => run("kick", { player: player.id }).then(() => setManaged(null))}
                  >
                    {t("kickGame")}
                  </button>
                </div>
              )}
              <div className="slots" role="img" aria-label={t("opened", { n: open.length })}>
                {CATEGORIES.map((category) => (
                  <span key={category} data-open={open.includes(category)} />
                ))}
              </div>
              {open.length === 0 ? (
                <p className="muted">{t("nothingOpen")}</p>
              ) : (
                <dl>
                  {open.map((category) => {
                    const { name, detail } = describeCard(category, character![category]!, texts, i18n);
                    return (
                      <div key={category}>
                        <dt>{t(`cat_${category}`)}</dt>
                        <dd>{detail ? `${name}, ${detail}` : name}</dd>
                      </div>
                    );
                  })}
                </dl>
              )}
              {(game.loot[id] ?? []).length > 0 && (
                <dl>
                  <div>
                    <dt>{t("loot")}</dt>
                    <dd>
                      {game.loot[id]!
                        .map((item) => describeCard(item.category, item, texts, i18n))
                        .map(({ name, detail }) => (detail ? `${name}, ${detail}` : name))
                        .join("; ")}
                    </dd>
                  </div>
                </dl>
              )}
              {state.phase === "round" && !out && (
                <p className="muted specials">{t("specialsLeft", { n: game.specialsLeft[id] ?? 0 })}</p>
              )}
              {game.specials[id] && (
                <p className="muted specials">
                  {game.specials[id].map((card) => (texts[card] ? local(texts[card].name) : "…")).join(", ")}
                </p>
              )}
            </li>
          );
        })}
      </ul>
    </>
  );
}
