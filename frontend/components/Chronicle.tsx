"use client";

import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages";
import type { CardTexts, Game, LogEntry } from "@/lib/types";

type Names = (id: string) => string;

/** Последствие записи хроники одной фразой. */
function useOutcome(texts: CardTexts, name: Names) {
  const { t, count, local } = useI18n();
  return (entry: LogEntry) => {
    const sign = entry.amount < 0 ? "minus" : "plus";
    let key = `out_${entry.outcome}`;
    if (entry.outcome === "capacity") key += `_${sign}`;
    if (entry.outcome === "months" || entry.outcome === "fertility") key += `_${sign}`;
    if (entry.outcome === "supply") key = entry.amount ? `${key}_${entry.resource}_${sign}` : "out_nothing";
    const items = entry.items.map((id) => (texts[id] ? local(texts[id]!.name) : "…")).join(", ");
    return t(key as MessageKey, {
      items,
      second: entry.second ? name(entry.second) : "",
      player: entry.player ? name(entry.player) : "",
      target: entry.target ? name(entry.target) : "",
      category: entry.category ? t(`cat_${entry.category}`).toLowerCase() : "",
      room: entry.room && texts[entry.room] ? local(texts[entry.room]!.name) : "",
      months: count("months", Math.abs(entry.amount)),
    });
  };
}

/** Событие или сыгранный козырь: крупно, пока о нём говорят. */
export function Happening({ entry, texts, name }: { entry: LogEntry; texts: CardTexts; name: Names }) {
  const { t, local } = useI18n();
  const outcome = useOutcome(texts, name);
  const card = texts[entry.card];
  const label =
    entry.source === "event"
      ? t("eventTitle")
      : entry.source === "outside"
        ? t("outsideBy", { name: name(entry.player!) })
        : name(entry.player!);
  return (
    <div className="happening" role="status">
      <span className="card-label">{label}</span>
      <strong>{card ? local(card.name) : "…"}</strong>
      {card?.story && <p>{local(card.story)}</p>}
      <p className="outcome">{outcome(entry)}</p>
    </div>
  );
}

/** Всё, что случилось за партию, от нового к старому. */
export function Chronicle({ game, texts, name }: { game: Game; texts: CardTexts; name: Names }) {
  const { t, local } = useI18n();
  const outcome = useOutcome(texts, name);
  const rounds = [...new Set(game.log.map((entry) => entry.round))].reverse();
  return (
    <section>
      <h2>{t("log")}</h2>
      {rounds.length === 0 && <p className="muted">{t("logEmpty")}</p>}
      {rounds.map((round) => (
        <div key={round}>
          <h3>{t("logRound", { n: round })}</h3>
          <ul className="log">
            {game.log
              .filter((entry) => entry.round === round)
              .map((entry, index) => {
                const card = texts[entry.card] ? local(texts[entry.card]!.name) : "…";
                const who =
                  entry.source === "event"
                    ? t("eventTitle")
                    : entry.source === "outside"
                      ? `${t("outsideTitle")}, ${name(entry.player!)}`
                      : name(entry.player!);
                return (
                  <li key={index}>
                    <strong>{t("logPlayed", { name: who, card })}</strong>
                    <span>{outcome(entry)}</span>
                  </li>
                );
              })
              .reverse()}
          </ul>
        </div>
      ))}
    </section>
  );
}
