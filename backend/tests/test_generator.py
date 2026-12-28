import itertools
from datetime import datetime, timezone

import pytest

from app.content import CATEGORIES, Card, ContentError, load_content
from app.rules import lobby, setup
from app.rules.errors import GameError
from app.rules.generator import deal, fits, game_seed, make_world, pool
from app.rules.rng import Stream
from app.rules.state import PACKS, Settings

CONTENT = load_content()
SECRET = "s" * 32
HUMORS, CHAOS = ("family", "dark", "adult", "all"), ("realism", "balance", "trash")
# Каждый пак отдельно и все вместе. Наборы посередине только добавляют карты
PACK_SETS = [[p] for p in PACKS] + [list(PACKS)]


def seed(code="123456", year=2026, players=12, settings=None, number=1, secret=SECRET):
    return game_seed(secret, code, year, players, settings or Settings(), number)


def test_same_input_same_deal():
    settings = Settings(packs=["dino", "space"], humor="all", chaos="trash")
    same = Settings(packs=["space", "dino"], humor="all", chaos="trash")
    fresh = load_content()
    assert deal(CONTENT, seed(settings=settings), 12, settings) == deal(fresh, seed(settings=same), 12, same)
    assert make_world(CONTENT, seed(), 0, settings) == make_world(fresh, seed(), 0, settings)


def test_every_input_changes_the_seed():
    seeds = [
        seed(), seed(code="123457"), seed(year=2027), seed(players=11), seed(number=2), seed(secret="t" * 32),
        seed(settings=Settings(humor="dark")), seed(settings=Settings(capacity=3)),
    ]
    assert len(set(seeds)) == len(seeds)


def test_known_deal_does_not_drift():
    """Закреплено намеренно: генератор на другой версии Python обязан дать то же."""
    rng = Stream(b"k" * 32)
    assert [rng.below(1000) for _ in range(6)] == EXPECTED


EXPECTED = [474, 484, 759, 808, 320, 944]


@pytest.mark.parametrize("packs, humor, chaos", list(itertools.product(PACK_SETS, HUMORS, CHAOS)))
def test_twelve_players_with_any_settings(packs, humor, chaos):
    settings = Settings(packs=packs, humor=humor, chaos=chaos)
    allowed = {"common", *packs}
    for number in range(1, 9):
        key = seed(settings=settings, number=number)
        characters = deal(CONTENT, key, 12, settings)
        ids = [c.id for ch in characters for c in ch.cards.values() if c.id]
        assert len(ids) == len(set(ids)) == 12 * 9
        for character in characters:
            check_character(character, allowed, humor)
        world = make_world(CONTENT, key, 0, settings)
        assert CONTENT.cards[world.cataclysm].pack in allowed
        assert world.rooms and world.broken_rooms and not set(world.rooms) & set(world.broken_rooms)


def check_character(character, packs, humor):
    assert tuple(character.cards) == CATEGORIES
    bio = character.cards["biology"].value
    assert 18 <= bio["age"] <= 95
    assert 0 <= character.cards["profession"].value["years"] <= bio["age"] - 18
    seen = set()
    for category, state in character.cards.items():
        assert state.open is False
        if category == "biology":
            continue
        card = CONTENT.cards[state.id]
        assert card.category == category and card.pack in packs
        assert humor == "all" or card.tone in ("family", humor)
        assert fits(card, bio["sex"], bio["age"], seen)
        seen.update(card.exclusive)
        if category == "health":
            assert state.value.get("level") in (card.levels or [None])


def test_pregnancy_only_where_possible():
    card = CONTENT.cards["health_pregnancy"]
    assert fits(card, "female", 30, set())
    assert not fits(card, "male", 30, set())
    assert not fits(card, "female", 60, set())
    assert not fits(card, "female", 30, {"fertility"})


def test_chaos_shifts_share_of_absurd_cards():
    def share(chaos):
        settings = Settings(chaos=chaos)
        ids = [c.id for n in range(60) for ch in deal(CONTENT, seed(settings=settings, number=n), 4, settings)
               for c in ch.cards.values() if c.id]
        return sum(CONTENT.cards[i].chaos == 2 for i in ids) / len(ids)

    low, middle, high = map(share, CHAOS)
    assert low < middle < high


def test_not_enough_cards_is_a_clear_error():
    with pytest.raises(GameError, match="not_enough_cards"):
        deal(CONTENT, seed(), 100, Settings())


def room_with(count):
    room, host, _ = lobby.create_room("123456", "Игрок 1")
    for i in range(2, count + 1):
        lobby.join(room, f"Игрок {i}")
    return room, host.id


def test_start_reroll_and_return():
    room, host = room_with(3)
    with pytest.raises(GameError, match="not_enough_players"):
        setup.start(room, host, CONTENT, SECRET, 2026)
    lobby.join(room, "Игрок 4")
    with pytest.raises(GameError, match="host_only"):
        setup.start(room, room.players[1].id, CONTENT, SECRET, 2026)
    room.settings.capacity = 4
    with pytest.raises(GameError, match="capacity_too_big"):
        setup.start(room, host, CONTENT, SECRET, 2026)
    room.settings.capacity = None
    setup.start(room, host, CONTENT, SECRET, 2026)
    first = room.model_copy(deep=True).game
    with pytest.raises(GameError, match="already_started"):
        lobby.join(room, "Опоздавший")
    worlds = {first.world.model_dump_json()}
    for _ in range(4):
        setup.reroll_world(room, host, CONTENT, SECRET)
        worlds.add(room.game.world.model_dump_json())
    assert len(worlds) == 5
    assert room.game.characters == first.characters
    setup.back_to_lobby(room, host)
    assert room.game is None and room.phase == "lobby"
    setup.start(room, host, CONTENT, SECRET, 2026)
    assert room.game.characters != first.characters, "вторая партия в комнате не должна повторять первую"


def test_year_is_kyiv_year():
    assert setup.kyiv_year(datetime(2026, 12, 31, 21, 59, tzinfo=timezone.utc)) == 2026
    assert setup.kyiv_year(datetime(2026, 12, 31, 22, 1, tzinfo=timezone.utc)) == 2027


GOOD = {
    "id": "trait_x", "category": "trait", "pack": "common", "tone": "family", "chaos": 0, "tags": [],
    "name": {"ru": "Имя", "uk": "Ім’я"}, "help": {"ru": "Текст", "uk": "Текст"},
}


@pytest.mark.parametrize(
    "change",
    [{"tags": ["ghost"]}, {"help": None}, {"name": {"ru": "Имя", "uk": ""}}, {"name": {"ru": "Имя", "uk": "Имы"}},
     {"name": {"ru": "Имя", "uk": "Iм’я"}}, {"chaos": 3}, {"pack": "ark"}, {"curable": True}, {"oops": 1}],
)
def test_broken_cards_are_rejected(change):
    Card.model_validate(GOOD)
    with pytest.raises(ValueError):
        Card.model_validate({**GOOD, **change})


def test_broken_file_names_the_card(tmp_path):
    (tmp_path / "professions.json").write_text('[{"id": "prof_x"}]')
    with pytest.raises(ContentError, match="professions.json, prof_x"):
        load_content(tmp_path)
