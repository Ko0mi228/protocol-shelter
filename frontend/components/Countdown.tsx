"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { play } from "@/lib/sound";
import type { Timer } from "@/lib/types";

/** Сервер шлёт остаток секунд, а не время: часы на телефонах часто врут. */
export function Countdown({ timer }: { timer: Timer }) {
  const { t } = useI18n();
  const [left, setLeft] = useState(timer.left);

  useEffect(() => {
    setLeft(timer.left);
    if (timer.paused) return;
    const end = performance.now() + timer.left * 1000;
    let before = timer.left;
    const tick = setInterval(() => {
      const now = Math.max(0, (end - performance.now()) / 1000);
      if (before > 10 && now <= 10) play("hurry");
      if (before > 0 && now === 0) play("time");
      before = now;
      setLeft(now);
    }, 250);
    return () => clearInterval(tick);
  }, [timer]);

  const seconds = Math.ceil(left);
  return (
    <span className="countdown" role="timer" data-low={seconds <= 10} data-paused={timer.paused}>
      {seconds === 0 ? t("timeUp") : `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`}
    </span>
  );
}
