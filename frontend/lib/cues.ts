import type { RoomState } from "./types";

export type Cue =
  | "join" | "start" | "turn" | "reveal" | "vote" | "exile" | "event" | "power"
  | "doors" | "chapter" | "awards" | "hurry" | "time" | "on";

const openCards = (state: RoomState) =>
  Object.values(state.game?.characters ?? {}).reduce(
    (sum, cards) => sum + Object.values(cards).filter((card) => card?.open).length,
    0,
  );

/**
 * Какой звук подходит к перемене. Не больше одного за раз: важное заглушает мелочи.
 * Первый кадр после входа молчит. Отмена тоже: везде сравнивается «стало больше».
 */
export function cueFor(before: RoomState | null, now: RoomState): Cue | null {
  if (!before || before.code !== now.code) return null;
  const [old, game] = [before.game, now.game];
  if (!game) return !old && now.players.length > before.players.length ? "join" : null;
  if (!old || old.number !== game.number) return "start";
  if (now.phase === "final") {
    if (before.phase !== "final") return "doors";
    const [was, shown] = [old.epilogue?.shown ?? 0, game.epilogue?.shown ?? 0];
    if (shown <= was) return null;
    return shown > (game.epilogue?.inside ?? game.epilogue?.outside)!.chapters.length ? "awards" : "chapter";
  }
  if (before.phase === "final") return null;

  if (game.exiled.length > old.exiled.length) return "exile";
  const myTurn = (g: typeof game) => g.stage === "reveal" && g.turns[0] === now.you;
  const news = game.log.length > old.log.length ? game.log.at(-1)!.source : null;
  if (news === "event" || news === "outside") return "event";
  if (myTurn(game) && !myTurn(old)) return "turn";
  if (game.vote && (!old.vote || old.vote.runoff !== game.vote.runoff || old.vote.kind !== game.vote.kind)) return "vote";
  if (news) return "power";
  return openCards(now) > openCards(before) ? "reveal" : null;
}
