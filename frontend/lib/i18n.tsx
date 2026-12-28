"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { messages, type Lang, type MessageKey } from "./messages";

const STORAGE_KEY = "shelter.lang";

type I18n = { lang: Lang; setLang: (lang: Lang) => void; t: (key: MessageKey) => string };
const Context = createContext<I18n | null>(null);

function readLang(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "ru" || saved === "uk") return saved;
  } catch {
    // хранилище запрещено: просто берём язык браузера
  }
  return navigator.language.toLowerCase().startsWith("uk") ? "uk" : "ru";
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("ru");

  // Язык известен только в браузере, поэтому после гидратации
  useEffect(() => setLangState(readLang()), []);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = (next: Lang) => {
    setLangState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // выбор подействует до перезагрузки
    }
  };

  return <Context value={{ lang, setLang, t: (key) => messages[lang][key] }}>{children}</Context>;
}

export function useI18n(): I18n {
  const value = useContext(Context);
  if (!value) throw new Error("useI18n вне I18nProvider");
  return value;
}

export function LangSwitch() {
  const { lang, setLang, t } = useI18n();
  return (
    <div className="lang" role="group" aria-label={t("language")}>
      <button type="button" lang="ru" aria-pressed={lang === "ru"} onClick={() => setLang("ru")}>
        Рус
      </button>
      <button type="button" lang="uk" aria-pressed={lang === "uk"} onClick={() => setLang("uk")}>
        Укр
      </button>
    </div>
  );
}
