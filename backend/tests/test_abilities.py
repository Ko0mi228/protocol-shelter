"""Способности, которые меняют биологию, голосование, вещи и сам бункер."""

import pytest

from app.content import CATEGORIES
from app.rules.generator import fits
from app.rules.state import CardState
from tests.test_play import CONTENT, fails
from tests.test_powers import SPECIALS, Desk


def cards(kind):
    chosen = [c for c in SPECIALS if c.effect.kind == kind and not c.effect.ghost]
    assert chosen, f"нет спецкарты {kind}"
    return pytest.mark.parametrize("card", chosen, ids=lambda c: c.id)


def again(t):
    """Разрешить те же карты ещё раз."""
    t.game.spent.clear()


def plain(category, count):
    """Карты, которые подойдут любому персонажу."""
    return [
        c.id for c in CONTENT.by_category[category]
        if not c.blank and not c.exclusive and all(fits(c, s, a, set()) for s in ("male", "female") for a in (18, 95))
    ][:count]


def discuss(t):
    """До обсуждения этого раунда."""
    while t.game.stage == "reveal":
        t.speak()


def to_round_two(t):
    discuss(t)
    t.next()
    while t.game.stage == "vote":
        t.ballots({p: "no" for p in t.play.voters()})
    t.next()
    assert t.game.round == 2


def vote(t, choices):
    if t.game.stage != "vote":
        discuss(t)
        t.next()
    t.ballots(choices)


def valid(t, player):
    bio = t.state(player, "biology").value
    return all(fits(CONTENT.cards[t.state(player, c).id], bio["sex"], bio["age"], set()) for c in CATEGORIES[2:])


# --- карты ---

@cards("shuffle")
def test_shuffle_only_open_cards(card):
    t, category = Desk(), card.effect.category
    fails("few_open", t.use, t.ids[0], card.id)
    for p, card_id in zip(t.ids, plain(category, 6)):
        t.game.characters[p].cards[category] = CardState(id=card_id, open=p != t.ids[5])
    before = [t.state(p, category).id for p in t.ids]
    t.use(t.ids[0], card.id)
    after = [t.state(p, category).id for p in t.ids]
    assert sorted(after) == sorted(before) and after != before and after[5] == before[5]


@cards("reveal_all")
def test_reveal_all(card):
    t, category = Desk(), card.effect.category
    t.game.exiled = [t.ids[4]]
    t.use(t.ids[0], card.id)
    assert [t.state(p, category).open for p in t.ids] == [True] * 4 + [False, True]
    again(t)
    fails("all_open", t.use, t.ids[1], card.id)


def test_renew_closes_a_new_card():
    t = Desk()
    a = t.ids[0]
    fails("few_open", t.use, a, "special_renew", None, "trait")
    old = t.state(a, "trait").id
    t.state(a, "trait").open = True
    fails("bad_target", t.use, a, "special_renew", None, "hobby")
    t.use(a, "special_renew", None, "trait")
    assert t.state(a, "trait").id != old and not t.state(a, "trait").open
    assert t.view(t.ids[1])["characters"][a]["trait"] is None


@cards("strip")
def test_strip(card):
    t, category = Desk(), card.effect.category
    a, b = t.ids[:2]
    t.use(a, card.id, b)
    assert CONTENT.cards[t.state(b, category).id].blank and t.state(b, category).open
    again(t)
    assert b not in t.powers.targets(a, card.effect), "у пустого рюкзака отнять нечего"


@cards("inherit")
def test_inherit_from_exiled(card):
    t, category = Desk(), card.effect.category
    a, b = t.ids[:2]
    fails("no_target", t.use, a, card.id, b)
    wanted = t.state(b, category).id
    t.game.exiled = [b]
    t.use(a, card.id, b)
    assert t.game.loot[a][0].id == wanted and CONTENT.cards[t.state(b, category).id].blank
    again(t)
    fails("no_target", t.use, a, card.id, b)


@cards("donate")
def test_donate(card):
    t, category = Desk(), card.effect.category
    a, b = t.ids[:2]
    mine = t.state(a, category).id
    t.use(a, card.id, b)
    assert t.game.loot[b][0].id == mine and t.state(a, category).id != mine
    t.powers._empty(a, category)
    again(t)
    fails("nothing_to_give", t.use, a, card.id, b)


def test_quiet_player_opens_nothing():
    t = Desk()
    fails("not_now", t.use, t.ids[0], "special_quiet_self")
    to_round_two(t)
    speaker = t.play.speaker
    closed = t.play.closed(speaker)
    t.use(speaker, "special_quiet_self")
    assert t.play.cards_to_open() == 0
    t.play.end_turn(speaker)
    assert t.play.closed(speaker) == closed
    again(t)
    fails("bad_target", t.use, t.play.speaker, "special_quiet_any", speaker)


@pytest.mark.parametrize("card_id", [
    "special_reborn", "special_younger", "special_older", "special_sexswap", "special_swap_bio", "special_two_bio",
    "prof_n_cosmet", "prof_n_plastic",
])
def test_biology_changes_keep_characters_valid(card_id):
    for seed in range(12):
        t = Desk(12, seed=seed)
        a, b, c = t.ids[:3]
        before = {p: dict(t.state(p, "biology").value) for p in (a, b, c)}
        t.powers.use(a, t.give(a, card_id), b, None, None, c)
        after = {p: t.state(p, "biology").value for p in (a, b, c)}
        assert after != before or card_id in ("special_younger", "special_older", "prof_n_cosmet")
        assert all(valid(t, p) for p in t.ids)
        ages = [t.state(p, "biology").value["age"] for p in t.ids]
        assert len(set(ages)) == 12 and all(18 <= x <= 95 for x in ages)
        if card_id == "special_sexswap":
            assert after[b]["age"] == before[b]["age"]
        if card_id == "special_swap_bio":
            assert (after[a], after[b]) == (before[b], before[a])
        if card_id == "special_two_bio":
            assert (after[b], after[c], after[a]) == (before[c], before[b], before[a])


def test_fertility():
    t = Desk()
    a, b = t.ids[:2]
    t.use(a, "special_sterile", b)
    assert t.state(b, "biology").value["fertile"] == "no"
    assert t.view(a)["characters"][b]["biology"] is None, "пол и возраст остались закрыты"
    again(t)
    fails("bad_target", t.use, a, "special_sterile", b)
    t.use(a, "special_fertile", b)
    assert t.state(b, "biology").value["fertile"] == "yes"


# --- голосование ---

def test_mark_adds_a_vote_against():
    t = Desk()
    to_round_two(t)
    a, b, c, d, e, f = t.ids
    t.use(a, "special_mark", b)
    vote(t, {a: b, b: c, c: b, d: c, e: c, f: d})
    # За c три голоса, против b два голоса и метка: ничья
    assert t.game.vote.runoff and set(t.game.vote.candidates) == {b, c}


def test_ban_and_pact():
    t = Desk()
    to_round_two(t)
    a, b, c, d = t.ids[:4]
    t.use(a, "special_ban", b)
    t.use(c, "special_pact", d)
    discuss(t)
    t.next()
    step = t.game.step
    fails("vote_banned", t.play.ballot, b, a, step)
    fails("vote_banned", t.play.ballot, c, d, step)
    fails("vote_banned", t.play.ballot, d, c, step)
    t.play.ballot(a, b, step)
    assert a not in t.view(b)["vote"]["choices"] and b in t.view(a)["vote"]["choices"]


def test_ban_cannot_stop_a_vote():
    t = Desk(4)
    t.game.exiled = t.ids[2:]
    t.game.round, t.game.capacity = 2, 1
    a, b = t.ids[:2]
    t.game.turns = []
    t.use(a, "special_pact", b)
    t.play._open_vote("exile")
    assert set(t.play.voters()) == {a, b} and t.game.bans == []


@pytest.mark.parametrize("lost", [True, False])
def test_friend(lost):
    t = Desk()
    to_round_two(t)
    a, b, c, d, e, f = t.ids
    t.use(a, "special_friend", b)
    assert t.game.extra_votes == {a: 1}
    loser = b if lost else c
    vote(t, {p: loser if p != loser else a for p in t.ids})
    assert t.game.exiled == [loser]
    assert t.game.muted == ([a] if lost else []) and t.game.friends == {}


def test_steal_vote_and_isolate():
    t = Desk()
    to_round_two(t)
    a, b, c, d = t.ids[:4]
    t.use(a, "special_steal_vote", b)
    t.use(c, "special_isolate", d)
    discuss(t)
    t.next()
    assert set(t.play.voters()) == set(t.ids) - {b, d}
    assert d not in t.game.vote.candidates and b in t.game.vote.candidates and t.game.extra_votes == {a: 1}


def test_tiebreak():
    t = Desk()
    to_round_two(t)
    a, b, c, d, e, f = t.ids
    t.use(a, "special_tiebreak")
    again(t)
    fails("judge_taken", t.use, b, "special_tiebreak")
    vote(t, {a: b, b: c, c: b, d: c, e: b, f: c})
    result = t.game.results[-1]
    assert t.game.exiled == [b] and result.by_judge == a and not result.by_lot and t.game.judge is None


def test_truce_skips_one_exile():
    t = Desk()
    discuss(t)
    fails("not_now", t.use, t.ids[0], "special_truce")
    t.next()
    t.ballots({p: "no" for p in t.play.voters()})
    t.next()
    t.use(t.ids[0], "special_truce")
    discuss(t)
    assert t.play.next_action() == "next_round"
    t.next()
    assert t.game.round == 3 and t.game.exiled == []
    discuss(t)
    assert t.play.next_action() == "vote"


def test_lawyer_restores_voting_cards():
    t = Desk()
    to_round_two(t)
    a, b, c, d, e, f = t.ids
    for player, card, target in ((a, "special_mark", b), (c, "special_ban", d), (e, "special_friend", f)):
        t.use(player, card, target)
    t.use(f, "special_tiebreak")
    vote(t, {p: b if p != b else a for p in t.ids})
    t.use(a, "prof_lawyer")
    assert (t.game.marks, t.game.bans, t.game.judge, t.game.friends) == ({b: 1}, [(d, c)], f, {e: f})


# --- бункер ---

def test_world_cards():
    t = Desk()
    a = t.ids[0]
    old = t.game.world.cataclysm
    t.use(a, "special_newend")
    world = t.game.world
    card = CONTENT.cards[world.cataclysm]
    assert world.cataclysm != old and card.months[0] <= world.months <= card.months[1]
    rooms = len(world.rooms)
    t.use(a, "special_addroom")
    world = t.game.world
    assert len(world.rooms) == rooms + 1 == len(set(world.rooms))
    broken = world.broken_rooms[0]
    t.use(a, "special_swaproom", room=broken)
    world = t.game.world
    assert broken not in world.rooms + world.broken_rooms and len(world.rooms) == rooms + 2
    feature = world.features[1]
    t.use(a, "special_newfeature", room=feature)
    world = t.game.world
    assert feature not in world.features and len(set(world.features)) == 3
    assert feature in {e["room"] for e in t.view(a)["log"]}
    months = world.months
    t.use(a, "special_later")
    t.use(a, "special_sooner")
    assert t.game.world.months == months
    t.game.world.months = 3
    again(t)
    fails("no_target", t.use, a, "special_sooner")


# --- изгнанные ---

GHOSTS = [c for c in SPECIALS if c.effect.ghost]


@pytest.mark.parametrize("card", GHOSTS, ids=lambda c: c.id)
def test_only_the_exiled_can_play_ghost_cards(card):
    t = Desk()
    a, b = t.ids[:2]
    room = t.game.world.rooms[0] if card.effect.kind == "break" else None
    target = b if card.effect.who else None
    fails("only_when_exiled", t.use, a, card.id, target, None, room)
    t.game.exiled = [a]
    t.use(a, card.id, target, None, room)
    assert t.last().player == a and card.id in t.game.spent
    t.game.removed = [t.ids[2]]
    again(t)
    fails("only_when_exiled", t.use, t.ids[2], card.id, target, None, room)


def test_nobody_holds_two_ghost_cards():
    from app.rules.generator import deal_specials
    from app.rules.state import Settings
    ghosts = {c.id for c in GHOSTS}
    for n in range(40):
        for hand in deal_specials(CONTENT, bytes([n]) * 32, 12, Settings(humor="all")):
            assert len(ghosts & set(hand)) < 2
