import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "@fontsource-variable/golos-text";
import "@fontsource-variable/sofia-sans-extra-condensed";
import { I18nProvider, LangSwitch } from "@/lib/i18n";
import { SoundSwitch } from "@/components/SoundSwitch";
import "./globals.css";

const title = "Протокол: Убежище";
const description = "Дискуссионная игра на выживание для компании от 4 до 12 человек";

export const metadata: Metadata = {
  title,
  description,
  // Так ссылка на комнату выглядит в чатах
  openGraph: { title, description, type: "website", locale: "ru_RU" },
  // Коды комнат в поиске ни к чему
  robots: { index: false },
};

export const viewport: Viewport = { themeColor: "#121a1b", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru" suppressHydrationWarning>
      <body>
        <I18nProvider>
          <header className="topbar">
            <SoundSwitch />
            <LangSwitch />
          </header>
          {children}
        </I18nProvider>
      </body>
    </html>
  );
}
