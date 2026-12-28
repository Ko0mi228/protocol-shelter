"""Графики вскрытия и изгнаний. Чистые функции без состояния."""

from __future__ import annotations

MIN_PLAYERS, MAX_PLAYERS = 4, 12
BASE_ROUNDS = 5

_REVEALS = (
    (6, (3, 3, 2, 1, 1)),
    (8, (3, 2, 2, 1, 1)),
    (10, (3, 2, 1, 1, 1)),
    (12, (2, 2, 1, 1, 1)),
)


def reveals_in_round(players_at_start: int, round_no: int) -> int:
    """Сколько карт вскрывает каждый. В добавленных раундах по одной."""
    if not MIN_PLAYERS <= players_at_start <= MAX_PLAYERS:
        raise ValueError("игроков должно быть от 4 до 12")
    if round_no > BASE_ROUNDS:
        return 1
    table = next(row for limit, row in _REVEALS if players_at_start <= limit)
    return table[round_no - 1]


def first_round_poll(players_at_start: int) -> bool:
    """Решают ли игроки в первом раунде, голосовать ли. Вчетвером не решают."""
    return players_at_start > 4


def plan_exiles(to_remove: int, next_round: int, *, double_second_round: bool = False) -> list[int]:
    """Изгнания по раундам, начиная с `next_round`; пустой список = игра окончена.

    В каждом раунде минимум одно изгнание, лишние уходят в конец. Когда обычные
    раунды кончились, добавляется по раунду на каждое оставшееся изгнание.
    `double_second_round`: в первом раунде голосование пропустили.
    """
    if to_remove <= 0:
        return []
    if double_second_round and next_round == 2 and to_remove >= 2:
        return [2, *plan_exiles(to_remove - 2, 3)]
    rounds = BASE_ROUNDS - next_round + 1
    if to_remove <= rounds or rounds <= 0:
        return [1] * to_remove
    base, extra = divmod(to_remove, rounds)
    return [base + (i >= rounds - extra) for i in range(rounds)]
