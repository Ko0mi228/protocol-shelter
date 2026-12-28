"use client";

import { useEffect, useRef } from "react";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages";
import { NEEDS, type Epilogue, type Fate } from "@/lib/types";

type Props = { epilogue: Epilogue; name: (id: string) => string; isHost: boolean; onNext: () => void };

/** Эпилог. Главы открывает ведущий, чтобы в голосовом чате все читали одно и то же. */
export function Story({ epilogue, name, isHost, onNext }: Props) {
  const { t, local } = useI18n();
  const { shown, inside, outside, awards, summary } = epilogue;
  const sides = [
    ["in", "inBunker", inside],
    ["out", "outBunker", outside],
  ] as const;
  const chapters = (inside ?? outside)?.chapters ?? [];
  const done = shown > chapters.length;

  // Новая глава появляется внизу: показываем её, но не дёргаем страницу при входе
  const last = useRef<HTMLElement>(null);
  const seen = useRef(shown);
  useEffect(() => {
    if (shown > seen.current) {
      const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
      last.current?.scrollIntoView({ behavior: still ? "auto" : "smooth" });
    }
    seen.current = shown;
  }, [shown]);

  return (
    <>
      <h2>{t("storyTitle")}</h2>
      {shown === 0 && <p>{t(isHost ? "storyWaitHost" : "storyWait")}</p>}

      {chapters.map(({ months }, i) => (
        <section key={months} className="chapter" ref={i === shown - 1 ? last : undefined}>
          <h3>{t(`chapter_${months}` as MessageKey)}</h3>
          <div className="sides">
            {sides.map(([key, label, fate]) =>
              fate ? (
                <div key={key} className="side" data-side={key}>
                  <SideHead label={t(label)} text={t("chance", { n: fate.chapters[i]!.chance })} chance={fate.chapters[i]!.chance} />
                  {fate.chapters[i]!.lines.map((line, n) => (
                    <p key={n} data-mood={line.mood}>{local(line)}</p>
                  ))}
                </div>
              ) : null,
            )}
          </div>
        </section>
      ))}

      {done && (
        <>
          <section className="chapter" ref={last}>
            <h3>{t("verdictTitle")}</h3>
            <div className="sides">
              {sides.map(([key, label, fate]) => (fate ? <Ending key={key} side={key} label={t(label)} fate={fate} /> : null))}
            </div>
            {summary.map((line, n) => (
              <p key={n} className="lead">{local(line)}</p>
            ))}
          </section>
          <section className="chapter">
            <h3>{t("awards")}</h3>
            <ul className="awards">
              {awards.map((award) => (
                <li key={award.id + award.player}>
                  <span className="award-title">{local(award.title)}</span>
                  <strong>{name(award.player)}</strong>
                  <p>{local(award.text)}</p>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}

      {isHost && !done && (
        <button type="button" className="button" onClick={onNext}>
          {t(`story_${shown}` as MessageKey)}
        </button>
      )}
    </>
  );
}

function SideHead({ label, text, chance }: { label: string; text: string; chance: number }) {
  return (
    <div className="side-head">
      <h4>{label}</h4>
      <span>{text}</span>
      <span className="chance" aria-hidden="true">
        <span style={{ width: `${chance}%` }} />
      </span>
    </div>
  );
}

function Ending({ side, label, fate }: { side: string; label: string; fate: Fate }) {
  const { t, local } = useI18n();
  const chance = fate.chapters.at(-1)?.chance ?? 0;
  return (
    <div className="side" data-side={side}>
      <SideHead label={label} text={t("chanceYear", { n: chance })} chance={chance} />
      {fate.verdict && <p className="verdict" data-bad={fate.verdict.mood === "bad"}>{local(fate.verdict)}</p>}
      {fate.needs && (
        <dl className="needs">
          {NEEDS.map((need) => (
            <div key={need}>
              <dt>{t(`need_${need}`)}</dt>
              <dd className="slots" role="img" aria-label={t("needLevel", { n: fate.needs![need] })}>
                {[1, 2, 3, 4, 5].map((step) => (
                  <span key={step} data-open={step <= fate.needs![need]} />
                ))}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
