"use client";

import { useState } from "react";
import { describeCard } from "@/lib/cardText";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages";
import type { CardTexts, Category, Game, Power } from "@/lib/types";

type Run = (action: string, fields?: object) => Promise<unknown>;
type Names = (id: string) => string;
type Props = { game: Game; texts: CardTexts; run: Run; name: Names };

/** Спецкарты и способность профессии: что умеют и можно ли сыграть сейчас. */
export function Powers({ game, texts, run, name }: Props) {
  const i18n = useI18n();
  const { t, local, error } = i18n;
  const [active, setActive] = useState<string | null>(null);

  return (
    <section>
      <h2>{t("yourPowers")}</h2>
      <p className="muted">{t("yourPowersHint")}</p>
      <ul className="cards">
        {game.powers.map((power) => {
          const text = texts[power.id];
          if (!text) return null;
          const ability = power.source === "ability";
          const about = ability
            ? t(`ability_${text.ability}` as MessageKey, {
                system: text.heals ? t(`sys_${text.heals}` as MessageKey) : "",
              })
            : text.help && local(text.help);
          return (
            <li key={power.id} className="card power" data-spent={power.spent} data-power={power.kind}>
              <div className="card-face">
                <span className="card-label">
                  {t(ability ? "powerAbility" : "powerSpecial")}
                  {power.spent && <em>{t("powerSpent")}</em>}
                </span>
                <strong>{local(text.name)}</strong>
                <p>{about}</p>
                {!power.spent && power.blocked && (
                  <span className="card-detail">{error(power.blocked)}</span>
                )}
              </div>
              {!power.blocked && active !== power.id && (
                <button type="button" className="button open-card" onClick={() => setActive(power.id)}>
                  {t("powerUse")}
                </button>
              )}
              {!power.blocked && active === power.id && (
                <PowerForm
                  power={power}
                  game={game}
                  texts={texts}
                  name={name}
                  onCancel={() => setActive(null)}
                  onUse={(fields) =>
                    run("use", { card: power.id, ...fields }).then((problem) => !problem && setActive(null))
                  }
                />
              )}
            </li>
          );
        })}
      </ul>
      {game.notes.length > 0 && (
        <>
          <h3>{t("notes")}</h3>
          <ul className="log">
            {game.notes.map((note, index) => {
              if (!note.category) {
                return <li key={index}>{t("noteEvent", { card: cardName(texts, note.id, local) })}</li>;
              }
              const shown = describeCard(
                note.category, { id: note.id, value: note.value, open: false }, texts, i18n,
              );
              return (
                <li key={index}>
                  {t("noteCard", {
                    name: name(note.player!),
                    category: t(`cat_${note.category}`).toLowerCase(),
                    card: shown.detail ? `${shown.name}, ${shown.detail}` : shown.name,
                  })}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </section>
  );
}

function cardName(texts: CardTexts, id: string | null, local: ReturnType<typeof useI18n>["local"]) {
  return id && texts[id] ? local(texts[id].name) : "…";
}

function PowerForm({
  power, game, texts, name, onUse, onCancel,
}: {
  power: Power; game: Game; texts: CardTexts; name: Names;
  onUse: (fields: object) => void; onCancel: () => void;
}) {
  const { t, local } = useI18n();
  const [target, setTarget] = useState<string | null>(null);
  const [second, setSecond] = useState<string | null>(null);
  const [category, setCategory] = useState<Category | null>(null);
  const [room, setRoom] = useState<string | null>(null);

  // Подсмотреть и заставить вскрыть можно только то, что ещё закрыто
  const onlyClosed = power.kind === "peek" || power.kind === "force";
  const categories = power.categories?.filter(
    (c) => !onlyClosed || (target !== null && !game.characters[target]?.[c]?.open),
  );
  const targetOk = !power.targets || (target !== null && power.targets.includes(target));
  const pairOk = !power.pair || (second !== null && second !== target);
  const categoryOk = !categories || (category !== null && categories.includes(category));
  const roomOk = !power.rooms || (room !== null && power.rooms.includes(room));

  return (
    <form
      className="power-form"
      onSubmit={(event) => {
        event.preventDefault();
        onUse({ target, second, category, room });
      }}
    >
      {power.targets && (
        <Choice label={t("pickTarget")} options={power.targets} value={target} onPick={setTarget} text={name} />
      )}
      {power.pair && target && (
        <Choice
          label={t("pickSecond")}
          options={power.targets!.filter((id) => id !== target)}
          value={second}
          onPick={setSecond}
          text={name}
        />
      )}
      {categories && targetOk && pairOk && (
        <Choice
          label={t("pickCategory")}
          options={categories}
          value={category}
          onPick={setCategory}
          text={(c) => t(`cat_${c}`)}
        />
      )}
      {power.rooms && (
        <Choice
          label={t(power.kind === "feature" ? "pickFeature" : "pickRoom")}
          options={power.rooms}
          value={room}
          onPick={setRoom}
          text={(id) => cardName(texts, id, local)}
        />
      )}
      <div className="player-actions">
        <button className="button" disabled={!targetOk || !pairOk || !categoryOk || !roomOk}>
          {t("powerConfirm", { name: cardName(texts, power.id, local) })}
        </button>
        <button type="button" className="button quiet" onClick={onCancel}>
          {t("powerCancel")}
        </button>
      </div>
    </form>
  );
}

function Choice<T extends string>({
  label, options, value, onPick, text,
}: { label: string; options: T[]; value: T | null; onPick: (value: T) => void; text: (value: T) => string }) {
  return (
    <fieldset>
      <legend>{label}</legend>
      <div className="chips">
        {options.map((option) => (
          <button
            key={option}
            type="button"
            className="chip"
            aria-pressed={value === option}
            onClick={() => onPick(option)}
          >
            {text(option)}
          </button>
        ))}
      </div>
    </fieldset>
  );
}
