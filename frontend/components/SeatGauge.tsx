"use client";

import { useI18n } from "@/lib/i18n";

/** Сколько людей поместится: фигурки внутри и за дверью. */
export function SeatGauge({ people, seats }: { people: number; seats: number }) {
  const { t, count } = useI18n();
  const inside = Math.min(people, seats);
  const outside = people - inside;
  const figure = (key: number) => (
    <svg key={key} viewBox="0 0 20 40" aria-hidden="true">
      <circle cx="10" cy="7" r="5" />
      <path d="M3 38V21a7 7 0 0 1 14 0v17z" />
    </svg>
  );
  return (
    <section className="gauge">
      <div className="gauge-row">
        <div className="gauge-in">{Array.from({ length: inside }, (_, i) => figure(i))}</div>
        {outside > 0 && <div className="gauge-out">{Array.from({ length: outside }, (_, i) => figure(i))}</div>}
      </div>
      <p>
        <strong>{t("gauge", { seats: count("seats", seats), people })}.</strong>{" "}
        {outside > 0 ? `${t("gaugeOut", { n: outside })}.` : t("gaugeFit")}
      </p>
    </section>
  );
}
