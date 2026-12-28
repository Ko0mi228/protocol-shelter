"""Тест на каждую спецкарту, способность профессии и событие."""

import random

import pytest

from app.content import CATEGORIES
from app.rules import generator
from app.rules.errors import GameError
from app.rules.play import Play
from app.rules.powers import Powers
from app.rules.state import CardState, Room, Settings
from app.view import view_for
from tests.test_play import CONTENT, NOW, Table, fails

SPECIALS = CONTENT.by_category["special"]
EVENTS = CONTENT.by_category["event"]
JOBS = [c for c in CONTENT.by_category["profession"] if c.power]


class Desk(Table):
    """Стол, где можно выдать нужную карту и сразу её применить."""

    def __init__(self, count=6, **kw):
        super().__init__(count, **kw)
        self.room.settings.events = False
        self.next()

    @property
    def powers(self):
        return Powers(self.play)

    def give(self, player, card_id):
        """Спецкарта в руку или профессия на стол. Возвращает id карты."""
        if card_id.startswith("prof_"):
            for other in self.ids:  # двух одинаковых профессий за столом не бывает
                if self.state(other, "profession").id == card_id:
                    self.game.characters[other].cards["profession"].id = "prof_welder"
            self.game.characters[player].cards["profession"] = CardState(
                id=card_id, value={"years": 0}, open=True
            )
        else:
            self.game.specials[player] = [card_id]
        return card_id

    def state(self, player, category):
        return self.game.characters[player].cards[category]

    def sick(self, player, card_id, level, open=True):
        self.game.characters[player].cards["health"] = CardState(id=card_id, value={"level": level}, open=open)

    def use(self, player, card_id, target=None, category=None, room=None):
        self.powers.use(player, self.give(player, card_id), target, category, room)

    def view(self, player):
        return view_for(self.room, player, set(self.ids), False, NOW, CONTENT)["game"]

    def last(self):
        return self.game.log[-1]


def curable(system):
    return next(c for c in CONTENT.by_category["health"] if c.system == system and c.curable and len(c.levels) > 1)


def test_every_kind_is_covered_by_content():
    kinds = {c.effect.kind for c in SPECIALS}
    assert kinds >= {
        "swap", "replace", "peek", "force", "shield", "double", "silence", "capacity",
        "repair", "break", "supply", "secret", "bonus", "revive",
    }
    assert {c.ability for c in JOBS} >= {
        "revive", "repair", "water", "food", "calm", "heal_any", "revote", "peek", "search",
        "guard", "forecast", "trade",
    }


@pytest.mark.parametrize("humor", ["family", "dark", "adult", "all"])
@pytest.mark.parametrize("chaos", ["realism", "balance", "trash"])
def test_two_specials_of_different_groups_for_twelve(humor, chaos):
    settings = Settings(humor=humor, chaos=chaos)
    for n in range(20):
        hands = generator.deal_specials(CONTENT, bytes([n]) * 32, 12, settings)
        dealt = [c for hand in hands for c in hand]
        assert len(hands) == 12 and len(set(dealt)) == 24
        for a, b in hands:
            assert CONTENT.cards[a].effect.group != CONTENT.cards[b].effect.group


@pytest.mark.parametrize("card", [c for c in SPECIALS if c.effect.kind == "swap"], ids=lambda c: c.id)
def test_swap(card):
    if card.effect.category == "biology":
        return  # отдельный тест в test_abilities.py
    t = Desk()
    a, b = t.ids[:2]
    category = card.effect.category or "extra"
    for p in (a, b):  # карты без требований, чтобы обмен был чистым
        plain = [c for c in CONTENT.by_category[category] if all(
            generator.fits(c, *t.state(q, "biology").value.values(), set()) and not c.exclusive for q in (a, b))]
        t.game.characters[p].cards[category].id = plain[t.ids.index(p)].id
    before = [t.state(p, category).id for p in (a, b)]
    t.use(a, card.id, b, None if card.effect.category else category)
    assert [t.state(p, category).id for p in (a, b)] == before[::-1]


def test_swap_that_does_not_fit_is_replaced_silently():
    t = Desk()
    a, b = t.ids[:2]
    t.game.characters[a].cards["biology"].value = {"sex": "male", "age": 18}
    t.game.characters[b].cards["biology"].value = {"sex": "female", "age": 40}
    adult = next(c for c in CONTENT.by_category["profession"] if c.requires and (c.requires.min_age or 0) > 18)
    t.game.characters[b].cards["profession"] = CardState(id=adult.id, value={"years": 15})
    t.game.characters[a].cards["profession"] = CardState(id="prof_cook", value={"years": 0})
    t.powers._swap(a, b, "profession")
    got = t.state(a, "profession")
    assert got.id != adult.id and got.value["years"] == 0
    assert t.state(b, "profession").id == "prof_cook"


@pytest.mark.parametrize("card", [c for c in SPECIALS if c.effect.kind == "replace"], ids=lambda c: c.id)
def test_replace(card):
    t = Desk()
    a, b = t.ids[:2]
    target = None if card.effect.who == "self" else b
    owner, category = target or a, card.effect.category or "large"
    before = t.state(owner, category).id
    t.use(a, card.id, target, None if card.effect.category else category)
    held = [c.id for ch in t.game.characters.values() for c in ch.cards.values() if c.id]
    assert t.state(owner, category).id != before and len(held) == len(set(held))
    assert not t.state(owner, category).open


@pytest.mark.parametrize("card_id", ["special_peek_any", "special_peek_health", "prof_detective", "prof_journalist"])
def test_peek_is_private_and_survives_undo(card_id):
    t = Desk()
    a, b, c = t.ids[:3]
    t.speak()  # чтобы было что отменять
    secret = t.state(b, "health").id
    fixed = card_id == "special_peek_health"
    t.use(a, card_id, b, None if fixed else "health")
    assert t.view(a)["notes"][0]["id"] == secret
    assert t.view(b)["notes"] == [] and t.view(c)["notes"] == []
    assert t.last().category is None and t.view(c)["characters"][b]["health"] is None
    t.play.undo(t.host)
    assert t.view(a)["notes"] and card_id in t.game.spent, "увиденное не отменить"
    if not card_id.startswith("prof_"):
        fails("already_used", t.use, a, card_id, b, "trait")


@pytest.mark.parametrize("card_id, category", [
    ("special_force_any", "trait"), ("special_force_extra", "extra"), ("prof_customs", "backpack"),
])
def test_force_open(card_id, category):
    t = Desk()
    a, b = t.ids[:2]
    t.use(a, card_id, b, category if card_id == "special_force_any" else None)
    assert t.view(t.ids[2])["characters"][b][category]["open"]
    t.play.undo(t.host)
    assert not t.state(b, category).open and card_id not in t.game.spent


@pytest.mark.parametrize("card_id", ["special_shield_self", "special_shield_other", "special_bonus_medic"])
def test_shield_lasts_until_next_exile(card_id):
    t = Desk()
    a, b = t.ids[:2]
    if card_id == "special_bonus_medic":
        fails("condition_not_met", t.use, a, card_id)
        t.give(a, "prof_cardiologist")
    t.use(a, card_id, b if card_id.endswith("other") else None)
    safe = b if card_id.endswith("other") else a
    t.to_vote()
    assert safe not in t.game.vote.candidates
    voter = next(p for p in t.ids if p != safe)
    fails("no_such_player", t.play.ballot, voter, safe, t.game.step)
    t.ballots({p: t.ids[4] if p == t.ids[5] else t.ids[5] for p in t.ids})
    assert t.game.exiled == [t.ids[5]]
    assert t.game.shields == [] and t.game.results[-1].shields == [safe]


@pytest.mark.parametrize("card_id", ["special_double", "special_double_other", "special_bonus_food"])
def test_double_vote(card_id):
    t = Desk()
    a, b, c, d, e, f = t.ids
    if card_id == "special_bonus_food":
        t.give(a, "prof_cook")
    strong = b if card_id.endswith("other") else a
    t.use(a, card_id, b if card_id.endswith("other") else None)
    t.to_vote()
    # 3:3 по людям, но у одного из голосующих против f голос двойной
    t.ballots({strong: f, c: f, d: f, (a if strong == b else b): c, e: c, f: c})
    assert t.game.exiled == [f] and t.game.extra_votes == {}


@pytest.mark.parametrize("card_id", ["special_silence", "special_silence_poll"])
def test_silence(card_id):
    t = Desk()
    a, b, c, d, e, f = t.ids
    t.use(a, card_id, b)
    t.talk()
    t.next()
    assert b in t.play.voters(), "в опросе первого раунда голосуют все"
    t.ballots({p: "yes" for p in t.ids})
    t.next()
    fails("muted", t.play.ballot, b, c, t.game.step)
    t.ballots({a: b, c: b, d: b, e: b, f: c})
    assert t.game.exiled == [b] and t.game.muted == []


def test_bodyguard_removes_one_vote():
    t = Desk()
    a, b, c, d, e, f = t.ids
    t.use(a, "prof_bodyguard", b)
    t.to_vote()
    t.ballots({a: c, b: c, c: b, d: b, e: b, f: d})
    assert t.game.vote.runoff and set(t.game.vote.candidates) == {b, c}, "3-1 против 2"


def test_bodyguard_can_cancel_the_only_vote():
    t = Desk(4)
    a, b, c, d = t.ids
    t.talk()
    t.next()
    t.use(a, "prof_bodyguard", b)
    t.to_vote()
    t.play.ballot(a, b, t.game.step)
    t.next()  # ведущий закрывает голосование с единственным голосом
    assert t.game.exiled == [b], "других голосов нет, жребий между теми, кого называли"


def test_capacity():
    t = Desk()
    assert t.game.capacity == 3
    t.use(t.ids[0], "special_seat_plus")
    assert t.game.capacity == 4 and t.view(t.ids[0])["toRemove"] == 2
    t.use(t.ids[1], "special_seat_minus")
    assert t.game.capacity == 3
    t.game.spent.clear()
    t.game.capacity = 1
    fails("capacity_limit", t.use, t.ids[2], "special_seat_minus")
    t.game.capacity = 6
    fails("capacity_limit", t.use, t.ids[3], "special_seat_plus")


def test_enough_seats_ends_game_without_vote():
    t = Desk()
    t.game.capacity = 5
    t.use(t.ids[0], "special_seat_plus")
    t.talk()
    t.next()
    assert t.room.phase == "final" and t.game.exiled == []


@pytest.mark.parametrize("card_id", ["special_repair", "prof_engineer", "prof_mechanic"])
def test_repair(card_id):
    t = Desk()
    room = t.game.world.broken_rooms[0]
    fails("bad_target", t.use, t.ids[0], card_id, None, None, "room_nowhere")
    t.use(t.ids[0], card_id, None, None, room)
    assert room in t.game.world.rooms and room not in t.game.world.broken_rooms


def test_break():
    t = Desk()
    room = t.game.world.rooms[0]
    t.use(t.ids[0], "special_break", None, None, room)
    assert room in t.game.world.broken_rooms and room not in t.game.world.rooms


@pytest.mark.parametrize("card_id, resource, amount", [
    ("special_food", "food", 3), ("special_leak", "water", -3),
    ("prof_plumber", "water", 2), ("prof_cook", "food", 2), ("prof_agronomist", "food", 2),
])
def test_supply(card_id, resource, amount):
    t = Desk()
    t.game.world.food_months = t.game.world.water_months = 10
    t.use(t.ids[0], card_id)
    assert getattr(t.game.world, f"{resource}_months") == 10 + amount
    assert (t.last().resource, t.last().amount) == (resource, amount)


def test_supply_never_negative():
    t = Desk()
    t.game.world.water_months = 1
    t.use(t.ids[0], "special_leak")
    assert t.game.world.water_months == 0 and t.last().amount == -1


def test_secret():
    t = Desk()
    assert t.view(t.ids[1])["world"]["secret"] is None
    t.use(t.ids[0], "special_secret")
    assert t.view(t.ids[1])["world"]["secret"]
    t.game.spent.clear()
    fails("secret_known", t.use, t.ids[2], "special_secret")


@pytest.mark.parametrize("card_id", ["special_revive", "prof_undertaker"])
def test_revive(card_id):
    t = Desk()
    fails("no_target", t.use, t.ids[0], card_id, t.ids[5])
    t.to_vote()
    t.exile(t.ids[5])
    t.use(t.ids[0], card_id, t.ids[5])
    assert t.game.exiled == [] and t.ids[5] in t.game.alive()
    assert t.game.to_remove() == 3
    t.next()
    assert t.ids[5] in t.game.turns


@pytest.mark.parametrize("job", [c for c in JOBS if c.heals], ids=lambda c: c.id)
def test_doctor_heals_only_own_system(job):
    t = Desk()
    a, b, c = t.ids[:3]
    other = next(x for x in CONTENT.by_category["health"] if x.curable and x.system and x.system != job.heals)
    t.sick(c, other.id, other.levels[0])
    ill = next((x for x in CONTENT.by_category["health"] if x.system == job.heals and x.curable), None)
    if ill is None:
        fails("no_target", t.use, a, job.id, c)
        return
    t.sick(b, ill.id, ill.levels[0], open=False)
    fails("no_target", t.use, a, job.id, b)
    t.sick(b, ill.id, ill.levels[0])
    fails("bad_target", t.use, a, job.id, c)
    t.use(a, job.id, b)
    assert t.state(b, "health").value == {"level": "cured"}
    fails("already_used", t.use, a, job.id, b)


def test_doctor_cannot_heal_self_or_with_closed_profession():
    t = Desk()
    a, b = t.ids[:2]
    job = next(c for c in JOBS if c.heals and any(
        h.system == c.heals and h.curable and len(h.levels) > 1 for h in CONTENT.by_category["health"]))
    ill = curable(job.heals)
    t.sick(a, ill.id, ill.levels[0])
    fails("no_target", t.use, a, job.id, a)
    t.sick(b, ill.id, ill.levels[0])
    t.give(a, job.id)
    t.state(a, "profession").open = False
    fails("profession_closed", t.powers.use, a, job.id, b, None, None)


def test_vet_heals_half_the_time():
    outcomes = {"heal": 0, "heal_failed": 0}
    ill = next(c for c in CONTENT.by_category["health"] if c.curable and {"light", "medium"} <= set(c.levels))
    for seed in range(60):
        t = Desk(seed=seed)
        t.sick(t.ids[1], ill.id, "light")
        t.use(t.ids[0], "prof_vet", t.ids[1])
        outcomes[t.last().outcome] += 1
        level = t.state(t.ids[1], "health").value["level"]
        assert level == ("cured" if t.last().outcome == "heal" else "medium")
        first = t.last().outcome
        t.play.undo(t.host)
        t.powers.use(t.ids[0], "prof_vet", t.ids[1], None, None)
        assert t.last().outcome == first, "отменой удачу не перебросить"
    assert min(outcomes.values()) >= 15


def test_psychologist():
    t = Desk()
    a, b = t.ids[:2]
    fails("no_target", t.use, a, "prof_psychologist", b)
    phobia = t.state(b, "phobia")
    phobia.open, phobia.value = True, {"level": "medium"}
    t.use(a, "prof_psychologist", b)
    assert t.state(b, "phobia").value == {"level": "light"}
    t.game.spent.clear()
    t.use(a, "prof_psychologist", b)
    assert t.state(b, "phobia").value == {"level": "overcome"} and t.last().outcome == "calm_full"


@pytest.mark.parametrize("own", [True, False])
def test_lawyer_cancels_exile(own):
    t = Desk()
    lawyer, loser = t.ids[0], t.ids[0] if own else t.ids[3]
    t.game.extra_votes = {t.ids[1]: 1}
    t.give(lawyer, "prof_lawyer")
    fails("only_after_vote", t.powers.use, lawyer, "prof_lawyer", None, None, None)
    t.to_vote()
    t.exile(loser)
    t.powers.use(lawyer, "prof_lawyer", None, None, None)
    assert t.game.exiled == [] and t.game.stage == "vote" and t.game.extra_votes == {t.ids[1]: 1}
    assert t.game.results[-1].cancelled
    t.exile(t.ids[4])
    assert t.game.exiled == [t.ids[4]]
    fails("already_used", t.powers.use, lawyer, "prof_lawyer", None, None, None)
    t.next()
    assert t.game.round == 2


def test_exiled_lawyer_cannot_save_another():
    t = Desk()
    t.give(t.ids[0], "prof_lawyer")
    t.to_vote()
    t.exile(t.ids[0])
    t.next()
    t.to_vote()
    t.exile(t.ids[3])
    fails("only_after_vote", t.powers.use, t.ids[0], "prof_lawyer", None, None, None)


def test_radio_knows_the_next_event():
    for seed in range(15):
        t = Desk(seed=seed)
        fails("events_off", t.use, t.ids[0], "prof_radio")
        t.room.settings.events = True
        t.use(t.ids[0], "prof_radio")
        promised = t.view(t.ids[0])["notes"][0]["id"]
        assert t.view(t.ids[1])["notes"] == []
        t.to_vote()
        t.exile(t.ids[5])
        t.powers.outside(t.ids[5], "good")
        t.next()
        event = t.last()
        assert event.source == "event" and event.card == promised, "и чужое событие не сбивает прогноз"


def test_merchant_needs_consent():
    t = Desk()
    a, b = t.ids[:2]
    bags = [t.state(p, "backpack").id for p in (a, b)]
    t.use(a, "prof_merchant", b)
    assert t.view(b)["offer"] and t.view(t.ids[2])["offer"] is None
    fails("no_offer", t.powers.answer_offer, t.ids[2], True)
    t.powers.answer_offer(b, False)
    assert [t.state(p, "backpack").id for p in (a, b)] == bags and "prof_merchant" not in t.game.spent
    fails("offer_wait", t.use, a, "prof_merchant", b)
    t.game.offer_refused_in = 0
    t.use(a, "prof_merchant", b)
    t.powers.answer_offer(b, True)
    assert "prof_merchant" in t.game.spent and t.last().outcome == "swap"


def test_who_and_when_can_act():
    t = Desk()
    a, b = t.ids[:2]
    fails("no_such_card", t.powers.use, a, "special_nope", None, None, None)
    fails("bad_target", t.use, a, "special_swap_trait", a)
    fails("bad_target", t.use, a, "special_swap_any", b, "biology")
    fails("bad_target", t.use, a, "special_force_any", b, "nonsense")
    t.use(a, "special_double")
    fails("already_used", t.use, a, "special_double")
    t.to_vote()
    fails("not_now", t.use, b, "special_silence", a)
    t.exile(b)
    fails("exiled_cannot_act", t.use, b, "special_seat_plus")


@pytest.mark.parametrize("event", EVENTS, ids=lambda c: c.id)
def test_every_event(event):
    t = Desk()
    world = t.game.world
    world.food_months = world.water_months = 10
    for p in t.ids:
        t.sick(p, curable("heart").id if any(c.system == "heart" for c in CONTENT.by_category["health"]) else
               next(c.id for c in CONTENT.by_category["health"] if c.curable), "light")
    before = t.game.model_copy(deep=True)
    t.powers._happen(event, "event", None)
    log, after = t.last(), t.game.world
    assert log.card == event.id and event.id in t.game.seen_events
    match event.effect.kind:
        case "supply":
            field = f"{event.effect.resource}_months"
            assert getattr(after, field) - 10 == event.effect.amount
        case "repair":
            assert log.room in after.rooms and log.room in before.world.broken_rooms
        case "break":
            assert log.room in after.broken_rooms and log.room in before.world.rooms
        case "secret":
            assert after.secret_open
        case "force":
            assert t.state(log.target, log.category).open
        case "replace":
            assert t.state(log.target, log.category).id != before.characters[log.target].cards[log.category].id
        case "give":
            assert [i.id for i in t.game.loot[log.target]] == log.items
        case "rotate":
            moved = [t.state(p, log.category).id for p in t.ids]
            assert moved != [before.characters[p].cards[log.category].id for p in t.ids]
        case "redeal":
            assert all(t.state(p, log.category).id != before.characters[p].cards[log.category].id for p in t.ids)
        case "shuffle":
            assert log.outcome == "nothing", "в начале партии ничего не вскрыто"
        case "reveal_all":
            assert all(t.state(p, log.category).open for p in t.ids)
        case "strip":
            assert CONTENT.cards[t.state(log.target, log.category).id].blank
        case "age":
            shift = t.state(log.target, "biology").value["age"] - before.characters[log.target].cards["biology"].value["age"]
            assert shift * event.effect.amount >= 0
        case "room_add":
            assert set(after.rooms) - set(before.world.rooms) == set(log.items)
        case "months":
            assert after.months - before.world.months == event.effect.amount
        case "illness":
            assert t.state(log.target, "health").value != before.characters[log.target].cards["health"].value
        case "none":
            assert log.outcome == "nothing"
        case kind:
            assert kind in ("calm", "scare"), f"событие {kind} не проверяется"


def test_event_with_nothing_to_do():
    t = Desk()
    t.game.world.secret_open = True
    t.powers._happen(CONTENT.cards["event_blueprint"], "event", None)
    assert t.last().outcome == "nothing"


def test_events_come_between_rounds_and_can_be_off():
    for on in (True, False):
        t = Desk()
        t.room.settings.events = on
        t.to_vote()
        t.exile(t.ids[5])
        assert t.game.log == []
        t.next()
        assert len(t.game.log) == (1 if on else 0)


def test_outside_event_once():
    t = Desk()
    t.room.settings.events = True
    fails("only_exiled", t.powers.outside, t.ids[0], "good")
    t.to_vote()
    t.exile(t.ids[5])
    assert t.view(t.ids[5])["canOutside"] and not t.view(t.ids[0])["canOutside"]
    fails("bad_target", t.powers.outside, t.ids[5], "chaos")
    t.powers.outside(t.ids[5], "bad")
    assert t.last().source == "outside" and CONTENT.cards[t.last().card].mood == "bad"
    fails("already_used", t.powers.outside, t.ids[5], "bad")


def test_random_games_keep_rules():
    """Случайные партии со всеми способностями, событиями и отменами."""
    kinds = set()
    for seed in range(24):
        rng = random.Random(seed)
        t = Table(rng.randint(4, 12), seed=seed)
        t.room.settings = Settings(humor="all", chaos="trash")
        for _ in range(900):
            if t.room.phase == "final":
                break
            step(t, rng, kinds)
            game = t.game
            assert 1 <= game.capacity <= len(game.order) and set(game.exiled).isdisjoint(game.alive())
            held = [c.id for ch in game.characters.values() for c in ch.cards.values() if c.id]
            held += [c.id for items in game.loot.values() for c in items]
            held = [i for i in held if not CONTENT.cards[i].blank]
            assert len(held) == len(set(held)) and all(len(ch.cards) == 10 for ch in game.characters.values())
            assert len(game.alive()) >= game.capacity
            for p, ch in game.characters.items():
                bio = ch.cards["biology"].value
                for c in CATEGORIES[2:]:
                    card = CONTENT.cards[ch.cards[c].id]
                    assert generator.fits(card, bio["sex"], bio["age"], set()), card.id
        assert t.room.phase == "final", f"партия {seed} не закончилась"
        assert len(t.game.alive()) == t.game.capacity
    assert len(kinds) >= 42, kinds


def step(t, rng, kinds):
    game = t.game
    if game.stage == "vote":
        voter = next(p for p in t.play.voters() if p not in game.vote.ballots)
        poll = game.vote.kind == "poll"
        options = ["yes", "no"] if poll else t.play.choices(voter)
        t.play.ballot(voter, rng.choice(options), game.step)
        return
    roll = rng.random()
    if game.offer:
        Powers(t.play).answer_offer(game.offer.target, rng.random() < 0.7)
    elif roll < 0.05 and game.history:
        t.play.undo(t.host)
    elif roll < 0.1 and game.exiled:
        try:
            Powers(t.play).outside(rng.choice(game.exiled), rng.choice(["good", "bad"]))
        except GameError as err:
            assert err.code == "already_used"
    elif roll < 0.5:
        actor, powers = rng.choice(t.ids), Powers(t.play)
        ready = [s for s in powers.sources(actor) if not powers.blocked(actor, s)]
        if not ready:
            return
        source = rng.choice(ready)
        options = powers.options(actor, source)
        target = rng.choice(options["targets"]) if options["targets"] is not None else None
        categories = options["categories"]
        if categories and source.effect.kind in ("peek", "force"):
            categories = [c for c in categories if c in t.play.closed(target)]
        Powers(t.play).use(
            actor, source.id, target, rng.choice(categories) if categories else None,
            rng.choice(options["rooms"]) if options["rooms"] is not None else None,
            rng.choice([p for p in options["targets"] if p != target]) if options["pair"] else None,
        )
        kinds.add(source.effect.kind)
    elif game.stage == "reveal":
        t.speak()
    else:
        t.next()


def test_state_survives_restart():
    t = Desk()
    t.use(t.ids[0], "special_peek_any", t.ids[1], "trait")
    copy = Room.model_validate_json(t.room.model_dump_json())
    assert Play(copy, NOW, CONTENT).game == t.game


def test_game_saved_by_older_version_continues():
    t = Table(5)
    data = t.room.model_dump(mode="json")
    for field in ("order", "opener", "entropy", "specials", "log", "effects", "next_event"):
        data["game"].pop(field, None)
    t.room = Room.model_validate(data)
    t.next()
    t.talk()
    assert t.game.stage == "discussion" and len(t.game.entropy) == 64
