"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { EnterForm } from "@/components/EnterForm";
import { useI18n } from "@/lib/i18n";
import { listSessions } from "@/lib/session";
import type { Session } from "@/lib/types";

export default function Home() {
  const { t } = useI18n();
  const router = useRouter();
  const [last, setLast] = useState<Session | null>(null);
  useEffect(() => setLast(listSessions()[0] ?? null), []);

  return (
    <main className="page">
      <h1>{t("title")}</h1>
      <p className="lead">{t("homeLead")}</p>
      {last && (
        <Link className="button wide" href={`/room/${last.code}`}>
          {t("comeBack", { code: last.code })}
        </Link>
      )}
      <EnterForm onEnter={(session) => router.push(`/room/${session.code}`)} />
      <Link className="diag-link" href="/diag">
        {t("openDiag")}
      </Link>
    </main>
  );
}
