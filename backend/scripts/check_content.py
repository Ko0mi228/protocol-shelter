"""Проверка колоды: python backend/scripts/check_content.py

Дубли, пустые переводы и неизвестные теги ловит ещё и сервер при старте. Здесь
дополнительно: похожие названия, длина, хватает ли карт на 12 игроков при любых
настройках, и сколько карт есть на самом деле.
"""

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.content import CATEGORIES, SYSTEMS, load_content  # noqa: E402
from app.rules.generator import fits, pool  # noqa: E402
from app.rules.state import Settings  # noqa: E402

TARGETS = {
    "profession": 300, "body": 80, "health": 250, "trait": 200, "hobby": 250, "phobia": 150, "large": 400,
    "backpack": 500, "extra": 500, "special": 100, "event": 100, "cataclysm": 60, "feature": 150,
}
NAME_LIMIT = 75
PLAYERS = 12


def problems(content) -> list[str]:
    found = []
    for category, cards in content.by_category.items():
        for lang in ("ru", "uk"):
            seen: dict[str, str] = {}
            for card in cards:
                name = getattr(card.name, lang)
                key = " ".join(re.findall(r"\w+", name.lower()))
                if key in seen:
                    found.append(f"{card.id}: то же название, что у {seen[key]} ({lang}: {name})")
                seen[key] = card.id
                if len(name) > NAME_LIMIT:
                    found.append(f"{card.id}: название длиннее {NAME_LIMIT} ({lang}, {len(name)})")
    doctors = {c.heals for c in content.by_category["profession"]}
    found += [f"нет врача для системы {s}" for s in sorted(SYSTEMS - doctors)]
    for humor in ("family", "dark", "adult", "all"):
        settings = Settings(humor=humor)
        for category in CATEGORIES:
            if category == "biology":
                continue
            cards = pool(content, category, settings)
            # Худший случай: все одного пола и возраста
            least = min(
                sum(fits(c, sex, age, set()) for c in cards) for sex in ("male", "female") for age in (18, 95)
            )
            if least < PLAYERS:
                found.append(f"{category}: только {least} карт при {humor}")
        if len(pool(content, "special", settings)) < PLAYERS * 2:
            found.append(f"special: меньше {PLAYERS * 2} карт при {humor}")
    return found


def main() -> int:
    content = load_content()
    print(f"{'категория':<12}{'есть':>6}{'цель':>6}  тона")
    for category, cards in content.by_category.items():
        extra = Counter(c.tone for c in cards if not c.blank)
        rest = ", ".join(f"{k} {n}" for k, n in sorted(extra.items()) if k != "family")
        print(f"{category:<12}{sum(not c.blank for c in cards):>6}{TARGETS.get(category, '-'):>6}  {rest}")
    print(f"{'всего':<12}{sum(not c.blank for c in content.cards.values()):>6}")
    found = problems(content)
    print("\n".join(found) or "Замечаний нет")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
