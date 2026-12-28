import json
import random

import pytest

from app.content import load_content
from app.rules import setup
from app.rules.epilogue import STEPS, Writer
from app.rules.state import Room
from app.view import view_for
from tests.test_play import Table, fails

CONTENT = load_content()


def finish(count=8, seed=1, humor="family", capacity=None):
    table = Table(count, capacity=capacity, seed=seed)
    table.room.settings.humor = humor
    rng = random.Random(seed)
    table.next()
    while table.room.phase == "round":
        if table.game.stage == "reveal":
            table.speak()
        elif table.game.stage == "vote":
            for voter in table.play.voters():
                if table.game.stage != "vote" or voter in table.game.vote.ballots:
                    break
                poll = table.game.vote.kind == "poll"
                choice = "yes" if poll else rng.choice(table.play.choices(voter))
                table.play.ballot(voter, choice, table.game.step)
        else:
            table.next()
    return table


def view(table, player=None):
    return view_for(table.room, player or table.guest, set(), False, table.now, CONTENT)["game"]


def texts(fate):
    return [line for chapter in fate.chapters for line in chapter.lines]


@pytest.mark.parametrize("count", range(4, 13))
@pytest.mark.parametrize("humor", ["family", "dark", "adult", "all"])
def test_everyone_is_in_the_story(count, humor):
    table = finish(count, seed=count, humor=humor)
    story = table.game.epilogue
    assert story.inside.players == table.game.alive() or set(story.inside.players) == set(table.game.alive())
    assert set(story.outside.players) == set(table.game.exiled)
    for fate in (story.inside, story.outside):
        assert [c.months for c in fate.chapters] == [3, 6, 9, 12]
        chances = [c.chance for c in fate.chapters]
        assert chances == sorted(chances, reverse=True) and all(3 <= c <= 97 for c in chances)
        assert all(1 <= level <= 5 for level in fate.needs.values())
        for player in fate.players:
            name = table.room.player(player).name + " "
            assert any(name in f"{line.ru} ".translate(str.maketrans(".,:;«»?!", " " * 8)) for line in texts(fate))
    said = texts(story.inside) + texts(story.outside) + [a.text for a in story.awards] + story.summary
    assert not any("{" in line.ru + line.uk for line in said)
    assert {a.player for a in story.awards} == set(table.ids)


def test_no_phrase_repeats():
    for seed in range(5):
        story = finish(12, seed).game.epilogue
        lines = [line.ru for line in texts(story.inside) + texts(story.outside)]
        assert len(lines) == len(set(lines))


def test_host_opens_chapters_and_nothing_leaks():
    table = finish()
    story = table.game.epilogue
    hidden = [line.ru for line in texts(story.inside) + texts(story.outside)] + [a.text.ru for a in story.awards]
    sent = json.dumps(view(table), ensure_ascii=False)
    assert view(table)["epilogue"]["shown"] == 0 and not any(text in sent for text in hidden)
    fails("host_only", table.play.next, table.guest, table.game.step)
    for step in range(1, STEPS + 1):
        assert table.play.next_action() == "epilogue"
        table.next()
        seen = view(table)["epilogue"]
        assert seen["shown"] == step and len(seen["inside"]["chapters"]) == min(step, 4)
        assert bool(seen["awards"]) == bool(seen["inside"]["verdict"]) == (step == STEPS)
    assert table.play.next_action() is None
    fails("wrong_phase", table.play.next, table.host, table.game.step)
    setup.back_to_lobby(table.room, table.host)


def test_double_click_opens_one_chapter():
    table = finish()
    step = table.game.step
    table.play.next(table.host, step)
    fails("already_moved", table.play.next, table.host, step)
    assert table.game.epilogue.shown == 1


def test_undo_opens_doors_and_story_stays_the_same():
    table = finish(6)
    before = table.game.epilogue.model_copy(deep=True)
    table.next()
    table.play.undo(table.host)
    assert table.room.phase == "round" and table.game.epilogue is None
    table.next()
    assert table.game.epilogue == before


def test_kick_in_final_keeps_story():
    table = finish(6)
    before = table.game.epilogue
    table.play.kick(table.host, next(p for p in table.game.alive() if p != table.host) if len(table.game.alive()) > 1 else table.guest)
    assert table.game.epilogue == before


def test_final_saved_before_epilogue():
    table = finish(5)
    saved = json.loads(table.room.model_dump_json())
    del saved["game"]["epilogue"]
    table.room = Room.model_validate(saved)
    assert table.play.next_action() is None
    assert view(table)["epilogue"] is None


def with_job(table, player, job, years=20):
    card = table.game.characters[player].cards["profession"]
    card.id, card.value = job, {"years": years}


def test_right_doctor_raises_chances():
    table = Table(6)
    ill = next(c for c in CONTENT.by_category["health"] if c.curable and "infection" in c.tags)
    doctor = next(c for c in CONTENT.by_category["profession"] if c.heals == ill.system)
    other = next(c for c in CONTENT.by_category["profession"] if c.heals and c.heals != ill.system and c.tags == doctor.tags)
    pair = table.ids[:2]
    for player in table.ids:
        table.game.characters[player].cards["health"].value = {"level": "cured"}
    health = table.game.characters[pair[0]].cards["health"]
    health.id, health.value = ill.id, {"level": "severe"}
    with_job(table, pair[1], doctor.id)
    right = Writer(table.room, CONTENT).raw(pair)["health"]
    with_job(table, pair[1], other.id)
    assert right > Writer(table.room, CONTENT).raw(pair)["health"]


def test_hunger_hurts_only_inside():
    table = Table(8)
    inside, outside = table.ids[:4], table.ids[4:]
    table.game.world.months = 14
    table.game.world.food_months = table.game.world.water_months = 14
    full = Writer(table.room, CONTENT)
    fed, wild = full.chances(inside, True), full.chances(outside, False)
    table.game.world.food_months = table.game.world.water_months = 2
    hungry = Writer(table.room, CONTENT)
    assert hungry.chances(inside, True)[-1] < fed[-1]
    assert hungry.chances(outside, False) == wild


def test_awards_follow_votes():
    table = finish(8, seed=3)
    votes = [r for r in table.game.results if r.kind == "exile" and r.exiled]
    against = [t for r in votes for t in r.ballots.values()]
    for award in table.game.epilogue.awards:
        if award.id == "teflon":
            assert award.player in table.game.alive()
            assert against.count(award.player) == max(against.count(p) for p in table.game.alive())
        if award.id == "puppet":
            hits = {p: sum(r.ballots.get(p) == r.exiled for r in votes) for p in table.ids}
            assert hits[award.player] == max(hits.values())
        if award.id == "regret":
            assert award.player in table.game.exiled


def test_name_with_braces_is_just_a_name():
    table = Table(4)
    for player in table.room.players:
        player.name = "{card}"
    story = Writer(table.room, CONTENT).write()
    assert "{card}" in " ".join(line.ru for line in texts(story.inside))
