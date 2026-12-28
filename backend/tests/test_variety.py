"""Разнообразие раздачи, добыча и карты, которые перетасовывают чужие характеристики."""

import pytest

from app.content import CATEGORIES
from app.rules import setup
from app.rules.generator import deal
from app.rules.state import CardState
from scripts.check_content import problems
from tests.test_play import CONTENT, Table, fails
from tests.test_powers import SPECIALS, Desk


def kind(name):
    return pytest.mark.parametrize("card", [c for c in SPECIALS if c.effect.kind == name], ids=lambda c: c.id)


def test_deck_has_no_problems():
    assert problems(CONTENT) == []


def test_nothing_repeats_at_the_table():
    for seed in range(30):
        table = Table(12, seed=seed)
        hands = deal(CONTENT, bytes([seed]) * 32, 12, table.room.settings)
        states = [c for ch in hands for c in ch.cards.values()]
        ids = [i for c in states for i in (c.id, c.value.get("quirk")) if i]
        ages = [ch.cards["biology"].value["age"] for ch in hands]
        assert len(set(ids)) == len(ids) and len(set(ages)) == 12


def test_next_games_bring_new_cards():
    table = Table(12)
    room = table.room
    dealt = []
    for _ in range(4):
        states = [c for ch in room.game.characters.values() for c in ch.cards.values() if c.id]
        hands = [c for hand in room.game.specials.values() for c in hand]
        dealt.append({c.id for c in states} | {room.game.world.cataclysm})
        assert len(set(hands)) == 24
        setup.back_to_lobby(room, table.host)
        setup.start(room, table.host, CONTENT, "s" * 32, 2026)
    for i, first in enumerate(dealt):
        for second in dealt[i + 1:]:
            # Телосложений хватает на четыре партии по 12, повторов быть не должно
            assert first.isdisjoint(second)


def test_world_reroll_never_repeats_cataclysm():
    table = Table(4)
    room, seen = table.room, set()
    for _ in range(15):
        assert room.game.world.cataclysm not in seen
        seen.add(room.game.world.cataclysm)
        setup.reroll_world(room, table.host, CONTENT, "s" * 32)


@pytest.mark.parametrize("card", [c for c in SPECIALS if c.effect.kind == "give" and not c.effect.ghost], ids=lambda c: c.id)
def test_give(card):
    t = Desk(seed=3)
    t.room.settings.humor = "all"
    a, b = t.ids[:2]
    owner = b if card.effect.who == "other" else a
    before = {c: s.id for c, s in t.game.characters[owner].cards.items()}
    t.use(a, card.id, b if owner == b else None)
    items = t.game.loot[owner]
    assert len(items) == (card.effect.amount or 1) and [i.id for i in items] == t.last().items
    for item in items:
        got = CONTENT.cards[item.id]
        assert got.category == card.effect.category and (not card.effect.tag or card.effect.tag in got.tags)
    assert before == {c: s.id for c, s in t.game.characters[owner].cards.items()}, "свои карты на месте"
    assert t.view(t.ids[4])["loot"][owner][0]["id"] == items[0].id, "добычу видят все"
    t.play.undo(t.host)
    assert t.game.loot == {}


@kind("steal")
def test_steal(card):
    t = Desk()
    a, b = t.ids[:2]
    category = card.effect.category
    wanted = t.state(b, category).id
    t.use(a, card.id, b)
    assert t.game.loot[a][0].id == wanted and t.game.loot[a][0].open
    assert t.state(b, category).id not in (wanted, None) and not t.state(b, category).open
    assert t.view(t.ids[3])["characters"][b][category] is None


@kind("swap_two")
def test_swap_two_others(card):
    t = Desk()
    a, b, c = t.ids[:3]
    category = card.effect.category or "phobia"
    choice = None if card.effect.category else category
    if category == "biology":
        return  # проверяется отдельно
    for p, n in ((b, 0), (c, 1)):
        plain = [x for x in CONTENT.by_category[category] if x.requires == type(x.requires)() and not x.exclusive]
        t.game.characters[p].cards[category].id = plain[n].id
    before = [t.state(p, category).id for p in (b, c)]
    fails("bad_target", t.powers.use, a, t.give(a, card.id), b, choice, None, b)
    fails("bad_target", t.powers.use, a, card.id, b, choice, None, a)
    fails("bad_target", t.powers.use, a, card.id, b, choice, None, None)
    t.powers.use(a, card.id, b, choice, None, c)
    assert [t.state(p, category).id for p in (b, c)] == before[::-1] and t.last().second == c


def test_swap_two_needs_two_others():
    t = Desk(4)
    t.game.exiled = t.ids[2:]
    fails("no_target", t.powers.use, t.ids[0], t.give(t.ids[0], "special_two_trait"), t.ids[1], None, None, None)


def test_rotate_moves_cards_around_the_circle():
    t = Desk()
    plain = [c.id for c in CONTENT.by_category["backpack"]][:6]
    for p, card_id in zip(t.ids, plain):
        t.game.characters[p].cards["backpack"] = CardState(id=card_id)
    t.game.exiled = [t.ids[2]]
    t.use(t.ids[0], "special_rotate_bag")
    got = [t.state(p, "backpack").id for p in t.ids]
    assert got == [plain[5], plain[0], plain[2], plain[1], plain[3], plain[4]], "изгнанный не участвует"


@pytest.mark.parametrize("card", [c for c in SPECIALS if c.effect.kind == "redeal"], ids=lambda c: c.id)
def test_redeal(card):
    t = Desk(12)
    before = [t.state(p, card.effect.category).id for p in t.ids]
    t.use(t.ids[0], card.id)
    after = [t.state(p, card.effect.category).id for p in t.ids]
    assert set(before).isdisjoint(after) and len(set(after)) == 12


def test_scare_calm_master_and_illness():
    t = Desk()
    a, b = t.ids[:2]
    fails("no_target", t.use, a, "special_scare", b)
    phobia = t.state(b, "phobia")
    phobia.open, phobia.value = True, {"level": "light"}
    t.use(a, "special_scare", b)
    assert t.state(b, "phobia").value == {"level": "medium"}
    t.use(a, "special_calm_card", b)
    assert t.state(b, "phobia").value == {"level": "light"}
    t.use(a, "special_master", b)
    assert t.state(b, "hobby").value == {"level": "master"}
    t.sick(b, "health_bronchitis", "light")
    t.use(a, "special_sick", b)
    assert t.state(b, "health").value == {"level": "medium"}


def test_loot_counts_for_bonus():
    t = Desk()
    a = t.ids[0]
    for category in CATEGORIES:
        t.state(a, category).open = False
    fails("condition_not_met", t.use, a, "special_bonus_food")
    t.game.loot[a] = [CardState(id="pack_stew", open=True)]
    t.use(a, "special_bonus_food")
    assert t.game.extra_votes == {a: 1}


def test_professions_can_give_and_swap():
    t = Desk()
    a, b, c = t.ids[:3]
    t.use(a, "prof_storekeeper")
    assert len(t.game.loot[a]) == 1
    t.powers.use(a, t.give(a, "prof_matchmaker"), b, "trait", None, c)
    assert t.last().outcome == "swap_two"
    t.use(a, "prof_pickpocket", b)
    assert len(t.game.loot[a]) == 2
