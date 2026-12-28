"use client";

import { describeCard } from "@/lib/cardText";
import { useI18n } from "@/lib/i18n";
import { CATEGORIES, type CardTexts, type Game, type RoomState } from "@/lib/types";

/** Что известно всем. Свои закрытые карты здесь тоже не показываем: на стол часто смотрят вместе. */
export function Table({ state, game, texts }: { state: RoomState; game: Game; texts: CardTexts }) {
  const i18n = useI18n();
  const { t } = i18n;
  return (
    <>
      <h2>{t("table")}</h2>
      <ul className="seats">
        {state.players.map((player) => {
          const character = game.characters[player.id];
          const open = CATEGORIES.filter((category) => character?.[category]?.open);
          return (
            <li key={player.id} className="seat" data-online={player.online}>
              <div className="player">
                <span className="lamp" aria-hidden="true" />
                <span className="player-name">{player.name}</span>
                {player.id === state.you && <span className="tag">{t("you")}</span>}
                {player.id === state.hostId && <span className="tag host">{t("host")}</span>}
                {!player.online && <span className="tag">{t("offline")}</span>}
              </div>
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
            </li>
          );
        })}
      </ul>
    </>
  );
}
