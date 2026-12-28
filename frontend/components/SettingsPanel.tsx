"use client";

import { useRef, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { CHAOS, HUMORS, PACKS, type RoomState, type Settings } from "@/lib/types";

const SPEECH = [0, 30, 45, 60, 90, 120];
const DISCUSSION = [0, 120, 180, 300, 420, 600];

type Props = { state: RoomState; send: (settings: Settings) => Promise<unknown> };

export function SettingsPanel({ state, send }: Props) {
  const { t, count } = useI18n();
  const isHost = state.you === state.hostId;
  // Черновик, чтобы два быстрых нажатия не затёрли друг друга до ответа сервера
  const [draft, setDraft] = useState<Settings | null>(null);
  const version = useRef(0);
  const settings = draft ?? state.settings;
  const people = state.players.length;

  const change = async (patch: Partial<Settings>) => {
    const next = { ...settings, ...patch };
    const mine = ++version.current;
    setDraft(next);
    await send(next);
    if (version.current === mine) setDraft(null);
  };

  const time = (seconds: number) =>
    seconds === 0
      ? t("noTimer")
      : seconds % 60 === 0
        ? t("minutes", { n: seconds / 60 })
        : t("seconds", { n: seconds });

  const seatOptions = Array.from({ length: Math.max(people - 1, settings.capacity ?? 0) }, (_, i) => i + 1);

  return (
    <section className="settings">
      <h2>{t("settings")}</h2>
      {!isHost && (
        <p className="muted">
          {t("settingsHost", { name: state.players.find((p) => p.id === state.hostId)?.name ?? "" })}
        </p>
      )}
      <fieldset disabled={!isHost}>
        <legend className="sr-only">{t("settings")}</legend>

        <div className="setting">
          <div className="setting-head">
            <h3 id="packs">{t("packs")}</h3>
            {isHost && settings.packs.length < PACKS.length && (
              <button type="button" className="link" onClick={() => change({ packs: [...PACKS] })}>
                {t("packsAll")}
              </button>
            )}
          </div>
          <div className="packs" role="group" aria-labelledby="packs">
            {PACKS.map((pack) => {
              const on = settings.packs.includes(pack);
              return (
                <label key={pack} className="pack">
                  <input
                    type="checkbox"
                    checked={on}
                    // Последний пак снять нельзя
                    disabled={on && settings.packs.length === 1}
                    onChange={() =>
                      change({ packs: on ? settings.packs.filter((p) => p !== pack) : [...settings.packs, pack] })
                    }
                  />
                  <span>
                    <strong>{t(`pack_${pack}`)}</strong>
                    <small>{t(`pack_${pack}_hint`)}</small>
                  </span>
                </label>
              );
            })}
          </div>
        </div>

        <div className="setting" role="radiogroup" aria-labelledby="humor">
          <h3 id="humor">{t("humor")}</h3>
          <div className="segments">
            {HUMORS.map((humor) => (
              <label key={humor}>
                <input
                  type="radio"
                  name="humor"
                  checked={settings.humor === humor}
                  onChange={() => change({ humor })}
                />
                <span>{t(`humor_${humor}`)}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="setting">
          <label className="slider">
            <h3>{t("chaos")}</h3>
            <input
              type="range"
              min={0}
              max={2}
              step={1}
              value={CHAOS.indexOf(settings.chaos)}
              aria-valuetext={t(`chaos_${settings.chaos}`)}
              onChange={(e) => change({ chaos: CHAOS[Number(e.target.value)] })}
            />
            <span className="slider-marks" aria-hidden="true">
              {CHAOS.map((chaos) => (
                <span key={chaos} data-on={chaos === settings.chaos}>
                  {t(`chaos_${chaos}`)}
                </span>
              ))}
            </span>
          </label>
        </div>

        <label className="setting row">
          <span>{t("capacity")}</span>
          <select
            value={settings.capacity ?? ""}
            onChange={(e) => change({ capacity: e.target.value ? Number(e.target.value) : null })}
          >
            <option value="">{t("capacityAuto")}</option>
            {seatOptions.map((n) => (
              <option key={n} value={n}>
                {count("seats", n)}
              </option>
            ))}
          </select>
        </label>
        {settings.capacity !== null && settings.capacity >= people && people > 1 && (
          <p className="problem">{t("capacityTooBig")}</p>
        )}

        <label className="setting row">
          <span>{t("speech")}</span>
          <select value={settings.speech_seconds} onChange={(e) => change({ speech_seconds: Number(e.target.value) })}>
            {SPEECH.map((n) => (
              <option key={n} value={n}>
                {time(n)}
              </option>
            ))}
          </select>
        </label>
        <label className="setting row">
          <span>{t("discussion")}</span>
          <select
            value={settings.discussion_seconds}
            onChange={(e) => change({ discussion_seconds: Number(e.target.value) })}
          >
            {DISCUSSION.map((n) => (
              <option key={n} value={n}>
                {time(n)}
              </option>
            ))}
          </select>
        </label>
        <label className="setting row">
          <span>{t("events")}</span>
          <input type="checkbox" checked={settings.events} onChange={(e) => change({ events: e.target.checked })} />
        </label>
      </fieldset>
    </section>
  );
}
