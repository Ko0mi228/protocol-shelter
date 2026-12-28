"""Ход партии: раунды, вскрытие, голосование, таймер, отмена."""

from __future__ import annotations

from collections import Counter

from ..content import CATEGORIES, Content
from .epilogue import STEPS, Writer
from .errors import GameError
from .lobby import other_player, require_host
from .rng import Stream, derive
from .schedule import first_round_poll, plan_exiles, reveals_in_round
from .state import Checkpoint, Game, Reveal, Room, Timer, Vote, VoteResult

HISTORY_LIMIT = 5
TIMER_STEP = 30
TIMER_MAX = 3600


class Play:
    """Действия над идущей партией. `now` передаётся снаружи ради тестов."""

    def __init__(self, room: Room, now: float, content: Content):
        if room.game is None:
            raise GameError("wrong_phase")
        self.room, self.game, self.now, self.content = room, room.game, now, content
        self.rng = self._stream()

    def _stream(self) -> Stream:
        """Одинаков для одинаковой ситуации: отмена и повтор дадут тот же результат."""
        g = self.game
        return Stream(derive(
            g.entropy.encode(), g.round, g.stage, len(g.log), len(g.exiled), len(g.results),
            len(g.turns), g.opened_this_turn,
        ))

    # --- что происходит сейчас ---

    @property
    def speaker(self) -> str | None:
        return self.game.turns[0] if self.game.stage == "reveal" and self.game.turns else None

    def closed(self, player_id: str) -> list[str]:
        cards = self.game.characters[player_id].cards
        return [c for c in CATEGORIES if not cards[c].open]

    def cards_to_open(self) -> int:
        """Сколько карт говорящий ещё должен вскрыть на этом ходу."""
        if self.speaker is None or self.speaker in self.game.excused:
            return 0
        quota = reveals_in_round(len(self.game.characters), self.game.round)
        return max(0, min(quota - self.game.opened_this_turn, len(self.closed(self.speaker))))

    def must_open(self) -> str | None:
        """Профессия обязательна в первом раунде: последнюю карту хода уже не выбрать."""
        if self.game.round == 1 and self.cards_to_open() == 1 and "profession" in self.closed(self.speaker):
            return "profession"
        return None

    def next_action(self) -> str | None:
        """Что сделает кнопка ведущего «дальше»."""
        game = self.game
        if self.room.phase == "intro":
            return "start_round"
        if self.room.phase == "final" and game.epilogue and game.epilogue.shown < STEPS:
            return "epilogue"
        if self.room.phase != "round":
            return None
        match game.stage:
            case "reveal":
                return "skip_turn"
            case "discussion":
                if game.to_remove() <= 0:
                    return "final"
                if game.truce == game.round:
                    return "next_round"
                if game.round > 1:
                    return "vote"
                return "poll" if first_round_poll(len(game.characters)) else "next_round"
            case "vote":
                return "close_vote"
        if game.to_remove() <= 0:
            return "final"
        last = game.results[-1]
        if (last.kind == "poll" and last.accepted) or game.votes_left > 0:
            return "vote"
        return "next_round"

    def voters(self) -> list[str]:
        """Кто голосует сейчас. В опросе первого раунда голосуют все."""
        game = self.game
        muted = game.muted if game.vote and game.vote.kind == "exile" else []
        return [p for p in game.alive() if p not in muted and self.choices(p)]

    def choices(self, player: str) -> list[str]:
        """За что или за кого этот игрок может отдать голос."""
        vote = self.game.vote
        if vote is None or vote.kind == "poll":
            return ["yes", "no"]
        return [p for p in vote.candidates if p != player and (player, p) not in self.game.bans]

    # --- таймер ---

    def _set_timer(self, seconds: int) -> None:
        self.game.timer = Timer(total=seconds, ends_at=self.now + seconds) if seconds else None

    def timer(self, actor: str, command: object) -> None:
        require_host(self.room, actor)
        timer = self.game.timer
        if self.room.phase != "round" or timer is None:
            raise GameError("no_timer")
        left = timer.remaining(self.now)
        match command:
            case "pause":
                timer.left, timer.ends_at = left, None
            case "resume":
                if timer.ends_at is None:
                    timer.ends_at = self.now + left
            case "add":
                left = min(left + TIMER_STEP, TIMER_MAX)
                timer.total = max(timer.total, round(left))
                if timer.ends_at is None:
                    timer.left = left
                else:
                    timer.ends_at = self.now + left
            case _:
                raise GameError("unknown_action")

    # --- отмена ---

    def _checkpoint(self, label: str, player: str | None = None) -> None:
        saved = self.game.model_copy(deep=True)
        if saved.timer:
            saved.timer.left, saved.timer.ends_at = saved.timer.remaining(self.now), None
        if label == "vote" and saved.vote:
            # Голоса уже видны всем, поэтому после отмены голосуют заново
            saved.vote.ballots = {}
        snapshot = saved.model_dump_json(exclude={"history"})
        self.game.history.append(Checkpoint(label=label, player=player, snapshot=snapshot))
        del self.game.history[:-HISTORY_LIMIT]

    def undo(self, actor: str) -> None:
        require_host(self.room, actor)
        if not self.game.history:
            raise GameError("nothing_to_undo")
        *history, last = self.game.history
        restored = Game.model_validate_json(last.snapshot)
        restored.history = history
        restored.step = self.game.step + 1
        # Увиденное не развидеть: тайные карты остаются потраченными, а заметки на месте
        restored.notes = self.game.notes
        restored.spent_secretly = self.game.spent_secretly
        restored.spent += [s for s in self.game.spent_secretly if s not in restored.spent]
        logged = {entry.card for entry in restored.log}
        restored.log += [
            e for e in self.game.log if e.card in restored.spent_secretly and e.card not in logged
        ]
        self.room.game = self.game = restored
        self.room.phase = "round" if restored.round else "intro"

    # --- смена этапов ---

    def _enter(self, stage: str, seconds: int = 0) -> None:
        self.game.stage = stage
        self.game.step += 1
        self._set_timer(seconds)

    def _start_round(self) -> None:
        game = self.game
        game.round += 1
        self.room.phase = "round"
        game.vote, game.votes_left, game.last_reveal, game.offer = None, 0, None, None
        game.excused = []
        if game.round > 1 and self.room.settings.events:
            Powers(self).between_rounds()
        # Каждый круг начинает следующий за тем, кто начинал прошлый
        shift = game.order.index(game.opener) + 1 if game.opener else 0
        alive = set(game.alive())
        circle = [p for p in game.order[shift:] + game.order[:shift] if p in alive]
        game.opener = circle[0]
        # Кому вскрывать нечего (только в добавленных раундах), тот ход пропускает
        game.turns = [p for p in circle if self.closed(p)]
        self._start_turn()

    def _start_turn(self) -> None:
        self.game.opened_this_turn = 0
        if self.game.turns:
            self._enter("reveal", self.room.settings.speech_seconds)
        else:
            self._enter("discussion", self.room.settings.discussion_seconds)

    def _finish_turn(self) -> None:
        self.game.turns.pop(0)
        self._start_turn()

    def _open_vote(self, kind: str) -> None:
        game, alive = self.game, self.game.alive()
        candidates: list[str] = []
        if kind == "exile":
            candidates = [p for p in alive if p not in game.shields]
            if len(candidates) < 2:
                # Игроки выбыли, и защищённых стало слишком много
                candidates, game.shields = alive, []
            if len(set(alive) - set(game.muted)) < 2:
                game.muted = []
        game.vote, game.offer = Vote(kind=kind, candidates=candidates), None
        self._someone_must_vote(2)
        self._enter("vote")

    def _someone_must_vote(self, needed: int) -> None:
        """Запреты спецкарт не должны оставить голосование без голосующих."""
        if len(self.voters()) < needed:
            self.game.bans = []

    def _open_exile_vote(self) -> None:
        game = self.game
        if game.votes_left <= 0:
            plan = plan_exiles(
                game.to_remove(), game.round, double_second_round=game.first_round_skipped
            )
            game.votes_left = plan[0]
        self._open_vote("exile")

    def _finish_game(self) -> None:
        game = self.game
        for character in game.characters.values():
            for card in character.cards.values():
                card.open = True
        game.world.secret_open = True
        game.vote, game.turns, game.timer = None, [], None
        game.epilogue = Writer(self.room, self.content).write()
        game.step += 1
        self.room.phase = "final"

    def next(self, actor: str, step: object) -> None:
        """Кнопка ведущего «дальше». `step` отсекает второе нажатие подряд."""
        require_host(self.room, actor)
        action = self.next_action()
        if action is None:
            raise GameError("wrong_phase")
        if step != self.game.step:
            raise GameError("already_moved")
        if action == "epilogue":
            # Без записи в историю: «отменить» в финале по-прежнему открывает двери
            self.game.epilogue.shown += 1
            self.game.step += 1
            return
        if action == "close_vote":
            if self.game.vote.kind == "exile" and not self.game.vote.ballots:
                raise GameError("no_ballots")
            self._resolve()
            return
        self._checkpoint("turn" if action == "skip_turn" else "stage", self.speaker)
        match action:
            case "start_round" | "next_round":
                self._start_round()
            case "skip_turn":
                self._open_missing()
                self._finish_turn()
            case "poll":
                self._open_vote("poll")
            case "vote":
                self._open_exile_vote()
            case "final":
                self._finish_game()

    # --- вскрытие ---

    def _open(self, player_id: str, category: str) -> None:
        self.game.characters[player_id].cards[category].open = True
        self.game.opened_this_turn += 1
        self.game.last_reveal = Reveal(player=player_id, category=category)

    def _open_missing(self) -> None:
        while self.cards_to_open() > 0:
            closed = self.closed(self.speaker)
            first = self.game.round == 1 and "profession" in closed
            self._open(self.speaker, "profession" if first else self.rng.choice(closed))

    def reveal(self, actor: str, category: object) -> None:
        if self.speaker != actor:
            raise GameError("not_your_turn")
        if self.cards_to_open() <= 0:
            raise GameError("enough_cards")
        if category not in self.closed(actor):
            raise GameError("no_such_card")
        if self.must_open() not in (None, category):
            raise GameError("profession_first")
        self._checkpoint("reveal", actor)
        self._open(actor, category)

    def end_turn(self, actor: str) -> None:
        if self.speaker != actor:
            raise GameError("not_your_turn")
        if self.cards_to_open() > 0:
            raise GameError("open_cards_first")
        self._checkpoint("turn", actor)
        self._finish_turn()

    # --- голосование ---

    def ballot(self, actor: str, choice: object, step: object) -> None:
        vote = self.game.vote
        if self.game.stage != "vote" or vote is None:
            raise GameError("wrong_phase")
        # Голос, отправленный до переголосования, не должен попасть в него
        if step != self.game.step:
            raise GameError("already_moved")
        if actor not in self.game.alive():
            raise GameError("exiled_cannot_vote")
        if actor not in self.voters():
            raise GameError("muted")
        if choice == actor:
            raise GameError("not_yourself")
        if vote.kind == "exile" and (actor, choice) in self.game.bans:
            raise GameError("vote_banned")
        if choice not in self.choices(actor):
            raise GameError("no_such_player")
        vote.ballots[actor] = choice
        if len(vote.ballots) == len(self.voters()):
            self._resolve()

    def _resolve(self) -> None:
        game, vote = self.game, self.game.vote
        self._checkpoint("vote")
        count = Counter(vote.ballots.values())
        if vote.kind == "poll":
            accepted = count["yes"] > count["no"]
            game.first_round_skipped = not accepted
            game.results.append(
                VoteResult(round=game.round, kind="poll", ballots=vote.ballots, accepted=accepted)
            )
            game.vote = None
            self._enter("result")
            return

        for voter, choice in vote.ballots.items():
            count[choice] += game.extra_votes.get(voter, 0)
        for player, votes in game.minus_votes.items():
            count[player] = max(0, count[player] - votes)
        for player, votes in game.marks.items():
            count[player] += votes
        # Только те, против кого есть голос: телохранитель мог обнулить единственный
        named = [p for p in vote.candidates if p in vote.ballots.values() or p in game.marks]
        most = max(count[p] for p in named)
        leaders = [p for p in named if count[p] == most]
        tie = len(leaders) > 1
        by_judge = game.judge if tie and vote.ballots.get(game.judge) in leaders else None
        if by_judge:
            leaders = [vote.ballots[by_judge]]
        if len(leaders) > 1 and not vote.runoff:
            game.results.append(VoteResult(round=game.round, kind="exile", ballots=vote.ballots))
            game.vote = Vote(kind="exile", candidates=leaders, runoff=True)
            self._someone_must_vote(1)
            self._enter("vote")
            return
        loser = self.rng.choice(leaders)
        result = VoteResult(
            round=game.round, kind="exile", ballots=vote.ballots, exiled=loser, by_lot=len(leaders) > 1,
            extra=game.extra_votes, minus=game.minus_votes, muted=game.muted, shields=game.shields,
            marks=game.marks, bans=game.bans, judge=game.judge, friends=game.friends, by_judge=by_judge,
        )
        game.extra_votes, game.minus_votes, game.marks, game.friends = {}, {}, {}, {}
        game.shields, game.bans, game.judge = [], [], None
        # Поручитель изгнанного молчит на следующем изгнании
        game.muted = [p for p, friend in result.friends.items() if friend == loser]
        if vote.runoff:
            result.first_ballots = game.results.pop().ballots
        game.results.append(result)
        game.exiled.append(loser)
        game.votes_left -= 1
        game.vote = None
        self._enter("result")

    # --- выбывание без голосования ---

    def kick(self, actor: str, target_id: object) -> None:
        require_host(self.room, actor)
        target = other_player(self.room, actor, target_id).id
        game = self.game
        if target in game.removed:
            raise GameError("no_such_player")
        if self.room.phase == "intro":
            # Раздача зависит от числа игроков, поэтому сначала в лобби
            raise GameError("lobby_first")
        was_alive, was_speaking = target in game.alive(), self.speaker == target
        self._checkpoint("kick", target)
        game.removed.append(target)
        if self.room.phase == "final" or not was_alive:
            return
        game.turns = [p for p in game.turns if p != target]
        if game.offer and target in (game.offer.sender, game.offer.target):
            game.offer = None
        if game.to_remove() <= 0:
            self._finish_game()
        elif was_speaking:
            self._start_turn()
        elif game.stage == "vote":
            self._drop_from_vote(target)

    def _drop_from_vote(self, target: str) -> None:
        vote = self.game.vote
        if vote.kind == "exile" and target in vote.candidates:
            # Голоса могли быть за него: честнее проголосовать заново
            if vote.runoff:
                self.game.results.pop()
            self._open_vote("exile")
            return
        vote.ballots.pop(target, None)
        self._someone_must_vote(1)
        if len(vote.ballots) == len(self.voters()):
            self._resolve()


# Внизу из-за взаимной ссылки: Powers работает поверх Play
from .powers import Powers  # noqa: E402
