"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { LocalText } from "./types";
import { messages, type Lang, type MessageKey, type PluralKey } from "./messages";

const STORAGE_KEY = "shelter.lang";

type Params = Record<string, string | number>;
type I18n = {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: MessageKey, params?: Params) => string;
  /** Число со словом в нужной форме: «1 игрок», «3 игрока», «5 игроков» */
  count: (key: PluralKey, n: number) => string;
  /** Перевод с сервера: карты приходят сразу на двух языках */
  local: (text: LocalText) => string;
  /** Текст ошибки сервера по её коду */
  error: (code: string) => string;
};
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

  const t = (key: MessageKey, params: Params = {}) =>
    messages[lang][key].replace(/\{(\w+)\}/g, (_, name) => String(params[name] ?? ""));
  const count = (key: PluralKey, n: number) => {
    const form = new Intl.PluralRules(lang).select(n);
    return t(`${key}_${form === "one" || form === "few" ? form : "many"}`, { n });
  };
  const error = (code: string) =>
    t(`err_${code}` in messages.ru ? (`err_${code}` as MessageKey) : "err_unknown");

  const local = (text: LocalText) => text[lang];

  return <Context value={{ lang, setLang, t, count, local, error }}>{children}</Context>;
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
