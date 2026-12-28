import random

import pytest

from app.content import load_content
from app.rules import lobby, setup
from app.rules.errors import GameError
from app.rules.generator import seating
from app.rules.play import Play
from app.rules.schedule import reveals_in_round
from app.rules.state import Room

CONTENT = load_content()
NOW = 1000.0


class Table:
    """Партия без сервера: удобные действия от имени игроков."""

    def __init__(self, count, capacity=None, seed=1):
        self.room, host, _ = lobby.create_room("123456", "Игрок 1")
        for i in range(2, count + 1):
            lobby.join(self.room, f"Игрок {i}")
        self.room.settings.capacity = capacity
        self.host, self.ids = host.id, [p.id for p in self.room.players]
        self.rng, self.now, self.seed = random.Random(seed), NOW, seed
        setup.start(self.room, self.host, CONTENT, "s" * 32, 2026)
        self.game.entropy = f"тест {seed}"
        # Дальше тесты называют игроков по местам за столом, а не по порядку входа
        self.ids = list(self.game.order)
        # Ведущего убрать нельзя, поэтому в тестах он всегда первый за столом
        shift = self.ids.index(self.host)
        self.ids = self.game.order = self.ids[shift:] + self.ids[:shift]

    @property
    def game(self):
        return self.room.game

    @property
    def guest(self):
        return next(p for p in self.ids if p != self.host)

    @property
    def play(self):
        # Каждое действие проходит через сохранение, как после перезапуска сервера
        self.room = Room.model_validate_json(self.room.model_dump_json())
        return Play(self.room, self.now, CONTENT)

    def next(self):
        self.play.next(self.host, self.game.step)

    def speak(self):
        speaker = self.play.speaker
        while self.play.cards_to_open():
            choice = self.play.must_open() or self.rng.choice(self.play.closed(speaker))
            self.play.reveal(speaker, choice)
        self.play.end_turn(speaker)

    def talk(self):
        while self.game.stage == "reveal":
            self.speak()

    def ballots(self, choices):
        step = self.game.step
        for voter, choice in choices.items():
            self.play.ballot(voter, choice, step)

    def exile(self, target):
        alive, before = self.game.alive(), len(self.game.exiled)
        other = next(p for p in alive if p != target)
        choices = {p: other if p == target else target for p in alive}
        self.ballots(choices)
        if len(alive) == 2:
            # Двое всегда голосуют друг против друга: после второй ничьей жребий
            assert self.game.vote.runoff
            self.ballots(choices)
            assert self.game.results[-1].by_lot
        else:
            assert self.game.exiled[-1] == target
        assert len(self.game.exiled) == before + 1

    def to_vote(self, first_round_vote=True):
        """Доводит раунд до голосования за изгнание."""
        self.talk()
        self.next()
        if self.game.vote and self.game.vote.kind == "poll":
            self.ballots({p: "yes" if first_round_vote else "no" for p in self.game.alive()})
            if first_round_vote:
                self.next()


def fails(code, func, *args):
    with pytest.raises(GameError) as err:
        func(*args)
    assert err.value.code == code


def play_out(table, first_round_vote):
    """Играет до конца, возвращает число изгнаний по раундам."""
    per_round = []
    table.next()
    while table.room.phase == "round":
        before = {p: 10 - len(table.play.closed(p)) for p in table.game.alive()}
        quota = reveals_in_round(len(table.ids), table.game.round)
        table.talk()
        for player, opened in before.items():
            assert 10 - len(table.play.closed(player)) - opened == min(quota, 10 - opened)
        if table.game.round == 1:
            assert all("profession" not in table.play.closed(p) for p in table.ids)
        count, round_no = 0, table.game.round
        while table.room.phase == "round" and table.game.round == round_no:
            if table.game.stage == "vote" and table.game.vote.kind == "poll":
                table.ballots({p: "yes" if first_round_vote else "no" for p in table.game.alive()})
            elif table.game.stage == "vote":
                table.exile(table.rng.choice(table.game.alive()))
                count += 1
            else:
                table.next()
        per_round.append(count)
    return per_round


TABLE = {
    (4, True): [0, 1, 1], (4, False): [0, 1, 1],
    (5, True): [1, 1, 1], (5, False): [0, 2, 1],
    (6, True): [1, 1, 1], (6, False): [0, 2, 1],
    (7, True): [1, 1, 1, 1], (7, False): [0, 2, 1, 1],
    (8, True): [1, 1, 1, 1], (8, False): [0, 2, 1, 1],
    (9, True): [1, 1, 1, 1, 1], (9, False): [0, 2, 1, 1, 1],
    (10, True): [1, 1, 1, 1, 1], (10, False): [0, 2, 1, 1, 1],
    (11, True): [1, 1, 1, 1, 2], (11, False): [0, 2, 1, 1, 2],
    (12, True): [1, 1, 1, 1, 2], (12, False): [0, 2, 1, 1, 2],
}


@pytest.mark.parametrize("count, first", TABLE)
def test_full_game(count, first):
    table = Table(count)
    assert play_out(table, first) == TABLE[count, first]
    assert len(table.game.alive()) == count // 2
    assert table.room.phase == "final"
    assert all(c.open for ch in table.game.characters.values() for c in ch.cards.values())
    assert table.game.world.secret_open


@pytest.mark.parametrize("count, capacity", [(4, 3), (4, 1), (5, 1), (12, 1), (12, 11)])
def test_manual_capacity(count, capacity):
    for first in (True, False):
        table = Table(count, capacity)
        assert sum(play_out(table, first)) == count - capacity
        assert table.game.round <= 5


def test_exiled_cards_stay_closed_until_final():
    table = Table(6)
    table.next()
    table.to_vote()
    table.exile(table.ids[2])
    assert table.play.closed(table.ids[2])
    assert not table.game.world.secret_open


def test_turn_rules():
    table = Table(5)
    table.next()
    first, second = table.ids[:2]
    fails("not_your_turn", table.play.reveal, second, "body")
    fails("open_cards_first", table.play.end_turn, first)
    fails("no_such_card", table.play.reveal, first, "secret")
    fails("no_such_card", table.play.reveal, first, ["body"])
    table.play.reveal(first, "body")
    fails("no_such_card", table.play.reveal, first, "body")
    table.play.reveal(first, "trait")
    assert table.play.must_open() == "profession"
    fails("profession_first", table.play.reveal, first, "hobby")
    table.play.reveal(first, "profession")
    fails("enough_cards", table.play.reveal, first, "hobby")
    table.play.end_turn(first)
    assert table.play.speaker == second
    table.talk()
    table.next()
    table.ballots({p: "no" for p in table.ids})
    table.next()
    assert table.game.round == 2 and table.play.speaker == second, "очередь сдвигается"


def test_order_is_random_and_each_round_starts_one_later():
    table = Table(6)
    joined = [p.id for p in table.room.players]
    assert sorted(table.ids) == sorted(joined)
    seats = {tuple(seating(bytes([n]) * 32, joined)) for n in range(50)}
    assert len(seats) > 40 and {s[0] for s in seats} == set(joined)
    a, b, c, d, e, f = table.ids
    table.next()
    assert table.game.turns == [a, b, c, d, e, f]
    table.to_vote()
    table.exile(b)
    table.next()
    assert table.game.turns == [c, d, e, f, a], "второго изгнали, начинает третий"
    table.to_vote()
    table.exile(f)
    table.next()
    assert table.game.turns == [d, e, a, c], "третий не начинает два круга подряд"


def test_host_skips_absent_player():
    table = Table(4)
    table.next()
    table.next()
    assert "profession" not in table.play.closed(table.ids[0])
    assert len(table.play.closed(table.ids[0])) == 7
    assert table.play.speaker == table.ids[1]


def test_double_click_is_ignored():
    table = Table(4)
    step = table.game.step
    table.play.next(table.host, step)
    fails("already_moved", table.play.next, table.host, step)
    fails("host_only", table.play.next, table.guest, table.game.step)


@pytest.mark.parametrize(
    "answers, accepted",
    [("yynnn", False), ("yyynn", True), ("nnnnn", False)],
)
def test_poll_majority(answers, accepted):
    table = Table(5)
    table.next()
    table.talk()
    table.next()
    assert table.game.vote.kind == "poll"
    table.ballots({p: {"y": "yes", "n": "no"}[a] for p, a in zip(table.ids, answers)})
    assert table.game.results[-1].accepted is accepted
    assert table.play.next_action() == ("vote" if accepted else "next_round")


def test_poll_tie_means_no_and_host_can_close_it():
    table = Table(6)
    table.next()
    table.talk()
    table.next()
    a, b, *_ = table.ids
    table.ballots({a: "yes", b: "no"})
    table.next()
    assert table.game.results[-1].accepted is False


def test_ballot_rules():
    table = Table(5)
    table.next()
    table.to_vote()
    a, b, c, d, e = table.ids
    step = table.game.step
    fails("not_yourself", table.play.ballot, a, a, step)
    fails("no_such_player", table.play.ballot, a, "yes", step)
    fails("no_such_player", table.play.ballot, a, {"x": 1}, step)
    fails("already_moved", table.play.ballot, a, b, step - 1)
    fails("no_ballots", table.next)
    table.ballots({a: b, b: c})
    table.ballots({a: c})  # передумал
    assert table.game.vote.ballots == {a: c, b: c}
    table.next()  # ведущий не ждёт остальных
    assert table.game.exiled == [c]
    table.next()
    table.talk()
    table.next()
    fails("exiled_cannot_vote", table.play.ballot, c, a, table.game.step)


def test_tie_runoff_then_decision():
    table = Table(5)
    table.next()
    table.to_vote()
    a, b, c, d, e = table.ids
    old = table.game.step
    table.ballots({a: b, b: a, c: a, d: b, e: c})
    assert table.game.vote.runoff and table.game.vote.candidates == [a, b]
    fails("already_moved", table.play.ballot, a, b, old)
    fails("no_such_player", table.play.ballot, c, d, table.game.step)
    table.ballots({a: b, b: a, c: a, d: a, e: b})
    assert table.game.exiled == [a]
    last = table.game.results[-1]
    assert last.first_ballots[e] == c and last.by_lot is False
    assert [r.kind for r in table.game.results] == ["poll", "exile"]


def test_second_tie_is_random():
    losers = set()
    for seed in range(20):
        table = Table(5, seed=seed)
        table.next()
        table.to_vote()
        a, b, c, d, e = table.ids
        for _ in range(2):
            table.ballots({a: b, b: a, c: a, d: b})
            table.next()
        assert table.game.results[-1].by_lot is True
        losers.add(table.game.exiled[0])
    assert losers == {a, b} or len(losers) >= 2


def test_undo_reveal_vote_and_limits():
    table = Table(5)
    table.next()
    first = table.play.speaker
    table.play.reveal(first, "body")
    fails("host_only", table.play.undo, table.guest)
    table.play.undo(table.host)
    assert "body" in table.play.closed(first)

    table.to_vote()
    a, b, *_ = table.ids
    table.exile(b)
    step = table.game.step
    table.play.undo(table.host)
    assert table.game.exiled == [] and table.game.vote.ballots == {} and table.game.stage == "vote"
    assert table.game.step > step, "старые нажатия не должны подойти к новому состоянию"
    table.exile(a)
    assert len(table.game.history) == 5


def test_undo_to_intro_and_from_final():
    table = Table(4)
    table.room.settings.events = False  # событие могло бы раскрыть тайну раньше
    table.next()
    table.play.undo(table.host)
    assert table.room.phase == "intro"
    fails("nothing_to_undo", table.play.undo, table.host)
    play_out(table, True)
    table.play.undo(table.host)
    assert table.room.phase == "round" and table.game.stage == "result"
    assert not table.game.world.secret_open


def test_kick_speaker_moves_turn():
    table = Table(6)
    table.next()
    table.speak()
    table.play.kick(table.host, table.ids[1])
    assert table.play.speaker == table.ids[2]
    assert table.game.to_remove() == 2
    table.play.undo(table.host)
    assert table.play.speaker == table.ids[1] and table.game.removed == []


def test_kick_during_vote():
    table = Table(7)
    table.next()
    table.to_vote()
    a, b, c, d, e, f, g = table.ids
    table.ballots({b: a, c: a})
    table.play.kick(table.host, g)
    assert table.game.vote.ballots == {} and g not in table.game.vote.candidates
    table.ballots({a: b, b: a, c: a, d: b, e: c, f: c})
    assert table.game.vote.runoff and table.game.vote.candidates == [a, b, c]
    table.ballots({a: b, b: a, c: a, d: a, e: a})
    table.play.kick(table.host, f)  # ждали только его
    assert table.game.exiled == [a]


def test_kicks_can_end_the_game():
    table = Table(4)
    table.next()
    fails("not_yourself", table.play.kick, table.host, table.host)
    table.play.kick(table.host, table.ids[1])
    fails("no_such_player", table.play.kick, table.host, table.ids[1])
    table.play.kick(table.host, table.ids[2])
    assert table.room.phase == "final"
    setup.back_to_lobby(table.room, table.host)
    assert [p.id for p in table.room.players] == [table.ids[0], table.ids[3]]


def test_extra_rounds_when_capacity_drops():
    """Задел для спецкарт: после пятого раунда добавляются раунды по одной карте."""
    table = Table(9)
    table.next()
    while table.game.round < 5:
        table.to_vote() if table.game.stage == "reveal" else None
        while table.game.stage == "vote":
            table.exile(table.game.alive()[-1])
        table.next()
    table.game.capacity = 2
    table.to_vote()
    assert table.game.votes_left == 3
    table.exile(table.game.alive()[-1])
    table.game.capacity, table.game.votes_left = 1, 0
    table.next()
    assert table.game.round == 6
    speaker = table.play.speaker
    assert table.play.cards_to_open() == 1
    card = table.play.closed(speaker)[0]
    table.play.reveal(speaker, card)
    table.play.end_turn(speaker)
    assert table.play.speaker != speaker


def test_timer():
    table = Table(4)
    fails("no_timer", table.play.timer, table.host, "pause")
    table.next()
    assert table.game.timer.remaining(NOW) == 60
    table.now += 20
    table.play.timer(table.host, "pause")
    table.now += 100
    assert table.game.timer.remaining(table.now) == 40
    table.play.timer(table.host, "add")
    table.play.timer(table.host, "resume")
    table.now += 10
    assert table.game.timer.remaining(table.now) == 60
    fails("host_only", table.play.timer, table.guest, "pause")
    fails("unknown_action", table.play.timer, table.host, "x")
    table.now += 500
    assert table.game.timer.remaining(table.now) == 0
    assert table.play.speaker == table.ids[0], "таймер сам ход не заканчивает"
