"use client";

import { useI18n } from "@/lib/i18n";
import type { CardTexts, World } from "@/lib/types";

export function WorldPanel({ world, seats, texts }: { world: World; seats: number; texts: CardTexts }) {
  const { t, count, local } = useI18n();
  const name = (id: string) => (texts[id] ? local(texts[id].name) : "…");
  const cataclysm = texts[world.cataclysm];
  const supply = (months: number) =>
    months < world.months ? `${count("months", months)}, ${t("notEnough")}` : count("months", months);

  const facts = (rows: [string, string, boolean?][]) => (
    <dl className="facts">
      {rows.map(([label, value, bad]) => (
        <div key={label} data-bad={bad}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );

  return (
    <>
      <section className="cataclysm">
        <h2>{name(world.cataclysm)}</h2>
        {cataclysm?.story && <p className="lead">{local(cataclysm.story)}</p>}
        {facts([
          [t("survivors"), `${world.survivors}%`],
          [t("destruction"), `${world.destruction}%`],
          [t("stayMonths"), count("months", world.months)],
          [t("threats"), cataclysm?.threats?.map(local).join(", ") ?? ""],
        ])}
      </section>
      <section>
        <h2>{t("bunker")}</h2>
        {facts([
          [t("seatsLabel"), String(seats)],
          [t("area"), t("sqm", { n: world.area })],
          [t("food"), supply(world.food), world.food < world.months],
          [t("water"), supply(world.water), world.water < world.months],
          [t("roomsOk"), world.rooms.map(name).join(", ")],
          [t("roomsBroken"), world.brokenRooms.map(name).join(", "), true],
          [t("features"), world.features.map(name).join(". ")],
        ])}
        <p className="secret">{world.secret ? name(world.secret) : t("secretHidden")}</p>
      </section>
    </>
  );
}
