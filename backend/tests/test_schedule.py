import pytest

from app.rules.schedule import first_round_poll, plan_exiles, reveals_in_round


def full_plan(players, to_remove, vote_in_first):
    if vote_in_first:
        return plan_exiles(to_remove, 1)
    return [0, *plan_exiles(to_remove, 2, double_second_round=first_round_poll(players))]


@pytest.mark.parametrize(
    "players, vote_in_first, expected",
    [
        (4, False, [0, 1, 1]),
        (5, True, [1, 1, 1]), (5, False, [0, 2, 1]),
        (6, True, [1, 1, 1]), (6, False, [0, 2, 1]),
        (7, True, [1, 1, 1, 1]), (7, False, [0, 2, 1, 1]),
        (8, True, [1, 1, 1, 1]), (8, False, [0, 2, 1, 1]),
        (9, True, [1, 1, 1, 1, 1]), (9, False, [0, 2, 1, 1, 1]),
        (10, True, [1, 1, 1, 1, 1]), (10, False, [0, 2, 1, 1, 1]),
        (11, True, [1, 1, 1, 1, 2]), (11, False, [0, 2, 1, 1, 2]),
        (12, True, [1, 1, 1, 1, 2]), (12, False, [0, 2, 1, 1, 2]),
    ],
)
def test_agreed_table(players, vote_in_first, expected):
    to_remove = players - players // 2
    assert full_plan(players, to_remove, vote_in_first) == expected


@pytest.mark.parametrize("players", range(4, 13))
def test_any_manual_capacity(players):
    for capacity in range(1, players):
        for vote in (True, False):
            plan = full_plan(players, players - capacity, vote)
            assert sum(plan) == players - capacity
            assert len(plan) <= 5
            assert all(n >= 1 for n in plan[1:])


@pytest.mark.parametrize(
    "to_remove, next_round, expected",
    [(0, 3, []), (-1, 3, []), (2, 5, [2]), (1, 6, [1]), (2, 6, [1, 1]), (3, 4, [1, 2])],
)
def test_recalculation(to_remove, next_round, expected):
    assert plan_exiles(to_remove, next_round) == expected


@pytest.mark.parametrize(
    "players, row",
    [(4, [3, 3, 2, 1, 1]), (6, [3, 3, 2, 1, 1]), (7, [3, 2, 2, 1, 1]), (8, [3, 2, 2, 1, 1]),
     (9, [3, 2, 1, 1, 1]), (10, [3, 2, 1, 1, 1]), (11, [2, 2, 1, 1, 1]), (12, [2, 2, 1, 1, 1])],
)
def test_reveals(players, row):
    assert [reveals_in_round(players, r) for r in range(1, 6)] == row
    assert reveals_in_round(players, 6) == 1
