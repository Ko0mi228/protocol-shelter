"use client";

import Link from "next/link";
import { useI18n } from "@/lib/i18n";

export default function Home() {
  const { t } = useI18n();
  return (
    <main className="page">
      <h1>{t("title")}</h1>
      <p className="lead">{t("homeLead")}</p>
      <p className="muted">{t("homeStage")}</p>
      <Link className="button" href="/diag">
        {t("openDiag")}
      </Link>
    </main>
  );
}
