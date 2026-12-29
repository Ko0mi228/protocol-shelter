"use client";

import { useEffect } from "react";
import { useI18n } from "@/lib/i18n";
import { setSound, unlockSound, useSound } from "@/lib/sound";

export function SoundSwitch() {
  const { t } = useI18n();
  const on = useSound();

  useEffect(() => {
    // touchend и click, а не pointerdown: iOS считает касанием только их
    const events = ["touchend", "click", "keydown"] as const;
    events.forEach((name) => document.addEventListener(name, unlockSound));
    return () => events.forEach((name) => document.removeEventListener(name, unlockSound));
  }, []);

  return (
    <button type="button" className="sound" aria-pressed={on} aria-label={t("sound")} title={t("sound")} onClick={() => setSound(!on)}>
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M4 9.5v5h3.5L12 19V5L7.5 9.5z" fill="currentColor" stroke="none" />
        {on ? <path d="M15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a7.8 7.8 0 0 1 0 11" /> : <path d="m16 9.5 5 5m0-5-5 5" />}
      </svg>
    </button>
  );
}
