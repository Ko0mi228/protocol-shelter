"use client";

import { useEffect, useRef, useState } from "react";
import { describeCard } from "@/lib/cardText";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages";
import { CATEGORIES, type CardTexts, type CardState, type Category, type Character } from "@/lib/types";

type Props = {
  character: Character;
  loot: CardState[];
  texts: CardTexts;
  /** Идёт ход этого игрока, и карту можно вскрыть */
  canOpen: boolean;
  mustOpen: Category | null;
  onOpen: (category: Category) => void;
};

export function MyCharacter({ character, loot, texts, canOpen, mustOpen, onOpen }: Props) {
  const i18n = useI18n();
  const { t, local } = i18n;
  const [open, setOpen] = useState<Category | null>(null);
  const hovered = useRef<Category | null>(null);
  const toggle = (category: Category) => setOpen((old) => (old === category ? null : category));

  // «?» открывает пояснение карты под курсором или в фокусе
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "?" || (event.target as HTMLElement).matches("input, textarea, select")) return;
      const focused = document.activeElement?.closest<HTMLElement>("[data-card]")?.dataset.card;
      const category = (focused as Category | undefined) ?? hovered.current;
      const id = category && character[category]?.id;
      if (category && id && texts[id]?.help) toggle(category);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [character, texts]);

  return (
    <>
      <h2>{t("myCharacter")}</h2>
      <p className="muted">
        {t("onlyYou")}{" "}
        <span className="desk-only">{t("helpKey")}</span>
      </p>
      <ul className="cards">
        {CATEGORIES.map((category) => {
          const card = character[category];
          if (!card) return null;
          const { name, detail, text } = describeCard(category, card, texts, i18n);
          const helpId = `help-${category}`;
          return (
            <li
              key={category}
              className="card"
              data-card={category}
              data-open={card.open}
              tabIndex={text?.help ? 0 : undefined}
              onMouseEnter={() => (hovered.current = category)}
              onMouseLeave={() => (hovered.current = null)}
            >
              <div className="card-face">
                <span className="card-label">
                  {t(`cat_${category}`)}
                  {card.open && <em>{t("openToAll")}</em>}
                </span>
                <strong>{name}</strong>
                {detail && <span className="card-detail">{detail}</span>}
              </div>
              {text?.help && (
                <button
                  type="button"
                  className="help"
                  aria-label={t("help", { name })}
                  aria-expanded={open === category}
                  aria-controls={helpId}
                  onClick={() => toggle(category)}
                >
                  ?
                </button>
              )}
              {canOpen && !card.open && (
                <button
                  type="button"
                  className="button open-card"
                  disabled={mustOpen !== null && mustOpen !== category}
                  aria-label={`${t("openCard")}: ${t(`cat_${category}`)}`}
                  onClick={() => onOpen(category)}
                >
                  {t("openCard")}
                </button>
              )}
              {text?.help && open === category && (
                <p id={helpId} className="card-help">
                  {local(text.help)}
                  {text.system &&
                    " " +
                      (text.curable
                        ? t("curable", { system: t(`sys_${text.system}` as MessageKey) })
                        : t("incurable"))}
                </p>
              )}
            </li>
          );
        })}
      </ul>
      {loot.length > 0 && (
        <section className="loot">
          <h3>{t("loot")}</h3>
          <ul className="cards">
            {loot.map((item) => {
              const category = item.id?.startsWith("large_") ? "large" : "backpack";
              const { name, detail, text } = describeCard(category, item, texts, i18n);
              return (
                <li key={item.id} className="card" data-open="true">
                  <div className="card-face">
                    <span className="card-label">{t(`cat_${category}`)}</span>
                    <strong>{name}</strong>
                    {detail && <span className="card-detail">{detail}</span>}
                    {text?.help && <p>{local(text.help)}</p>}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </>
  );
}
