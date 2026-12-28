import type { useI18n } from "./i18n";
import type { CardState, CardTexts, Category } from "./types";
import type { MessageKey } from "./messages";

type I18n = ReturnType<typeof useI18n>;

/** Название карты и приписка к нему: стаж, степень, уровень или возраст. */
export function describeCard(category: Category, card: CardState, texts: CardTexts, i18n: I18n) {
  const { t, count, local } = i18n;
  const { value } = card;
  const text = card.id ? texts[card.id] : undefined;
  if (category === "biology") {
    const years = count("years", value.age ?? 0);
    const detail = value.fertile ? `${years}, ${t(`fertile_${value.fertile}`)}` : years;
    return { name: value.sex ? t(`sex_${value.sex}`) : "", detail, text };
  }
  let detail = "";
  if (value.years !== undefined) {
    detail = value.years ? t("experience", { years: count("years", value.years) }) : t("noExperience");
  } else if (value.level) {
    detail = t(`${category}_${value.level}` as MessageKey);
  }
  const quirk = value.quirk ? texts[value.quirk] : undefined;
  if (quirk) detail = local(quirk.name);
  return { name: text ? local(text.name) : "…", detail, text };
}
