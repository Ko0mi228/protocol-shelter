// Какой звук играет при какой перемене: npm test
import assert from "node:assert";
import test from "node:test";
import { cueFor } from "../lib/cues.ts";

const game = (fields = {}) => ({
  number: 1, characters: { a: { body: null } }, exiled: [], log: [], turns: ["b", "a"], stage: "reveal",
  vote: null, epilogue: null, ...fields,
});
const round = (fields) => ({ code: "1", you: "a", phase: "round", players: [1], game: game(fields) });
const lobby = (count) => ({ code: "1", you: "a", phase: "lobby", players: Array(count).fill(1), game: null });
const final = (shown) => ({
  ...round({ epilogue: { shown, inside: { chapters: Array(Math.min(shown, 4)).fill(0) }, outside: null } }),
  phase: "final",
});
const vote = (runoff = false) => ({ kind: "exile", runoff });
const opened = { characters: { a: { body: { open: true } } } };

const cases = [
  ["первый кадр после входа", null, round(), null],
  ["другая комната", { ...round(), code: "2" }, round(), null],
  ["кто-то вошёл", lobby(1), lobby(2), "join"],
  ["кто-то вышел", lobby(2), lobby(1), null],
  ["раздача", lobby(4), { ...round(), phase: "intro" }, "start"],
  ["назад в лобби", round(), lobby(4), null],
  ["мой ход", round(), round({ turns: ["a"] }), "turn"],
  ["мой ход продолжается", round({ turns: ["a"] }), round({ turns: ["a"] }), null],
  ["карта вскрыта", round(), round(opened), "reveal"],
  ["вскрытие отменено", round(opened), round(), null],
  ["голосование", round(), round({ stage: "vote", vote: vote() }), "vote"],
  ["чей-то голос", round({ vote: vote() }), round({ vote: vote() }), null],
  ["переголосование", round({ vote: vote() }), round({ vote: vote(true) }), "vote"],
  ["изгнание", round({ vote: vote() }), round({ exiled: ["b"] }), "exile"],
  ["изгнание отменено", round({ exiled: ["b"] }), round(), null],
  ["событие важнее хода", round(), round({ turns: ["a"], log: [{ source: "event" }] }), "event"],
  ["козырь", round(), round({ log: [{ source: "special" }] }), "power"],
  ["двери закрылись", round(), final(0), "doors"],
  ["первая глава", final(0), final(1), "chapter"],
  ["последняя глава", final(3), final(4), "chapter"],
  ["награды", final(4), final(5), "awards"],
  ["финал отменён", final(5), round(), null],
];
for (const [name, before, now, cue] of cases) test(name, () => assert.equal(cueFor(before, now), cue));
