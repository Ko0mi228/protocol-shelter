"use client";

import { useState } from "react";
import { describeCard } from "@/lib/cardText";
import { useI18n } from "@/lib/i18n";
import type { CardTexts, Game, RoomState, Vote, VoteResult } from "@/lib/types";

type Run = (action: string, fields?: object) => Promise<unknown>;
type Names = (id: string) => string;

export function Ballot({
  state, game, vote, texts, name, run,
}: { state: RoomState; game: Game; vote: Vote; texts: CardTexts; name: Names; run: Run }) {
  const i18n = useI18n();
  const { t } = i18n;
  const [choice, setChoice] = useState<string | null>(vote.mine);
  const voters = vote.voters;
  const { shields, muted, extra, minus, marks, bans, judge } = game.effects;
  const names = (ids: string[]) => ids.map(name).join(", ");
  const waiting = voters.filter((id) => !vote.voted.includes(id));
  const canVote = voters.includes(state.you);
  const cast = (value: string) => run("ballot", { choice: value, step: game.step });
  const mineLabel = vote.kind === "poll" ? (id: string) => t(id === "yes" ? "yes" : "no") : name;

  return (
    <>
      <p>{t(vote.kind === "poll" ? "pollHint" : vote.runoff ? "runoffHint" : "voteHint")}</p>
      {vote.kind === "exile" && (
        <>
          {muted.includes(state.you) && <p className="notice">{t("mutedYou")}</p>}
          <Modifiers extra={extra} minus={minus} marks={marks} name={name} />
          {bans.map(([voter, candidate]) => (
            <p key={voter + candidate} className="muted">
              {t("banNote", { name: name(voter), target: name(candidate) })}
            </p>
          ))}
          {judge && <p className="muted">{t("judgeNote", { name: name(judge) })}</p>}
          {shields.length > 0 && <p className="muted">{t("shielded", { names: names(shields) })}</p>}
        </>
      )}
      {canVote && vote.kind === "poll" && (
        <div className="player-actions">
          {(["yes", "no"] as const).map((value) => (
            <button
              key={value}
              type="button"
              className={vote.mine === value ? "button" : "button quiet"}
              aria-pressed={vote.mine === value}
              onClick={() => cast(value)}
            >
              {t(value === "yes" ? "pollYes" : "pollNo")}
            </button>
          ))}
        </div>
      )}
      {canVote && vote.kind === "exile" && (
        <form
          className="ballot"
          onSubmit={(event) => {
            event.preventDefault();
            if (choice) void cast(choice);
          }}
        >
          {vote.choices.map((id) => {
              const job = game.characters[id]?.profession;
              return (
                <label key={id}>
                  <input type="radio" name="ballot" checked={choice === id} onChange={() => setChoice(id)} />
                  <span>
                    <strong>{name(id)}</strong>
                    {job?.open && <small>{describeCard("profession", job, texts, i18n).name}</small>}
                  </span>
                </label>
              );
            })}
          <button className="button wide" disabled={!choice || choice === vote.mine}>
            {choice ? t("voteFor", { name: name(choice) }) : t("votePick")}
          </button>
        </form>
      )}
      {vote.mine && <p>{t("myVote", { name: mineLabel(vote.mine) })}</p>}
      <p className="muted">
        {t("votedCount", { n: vote.voted.length, all: voters.length })}.{" "}
        {waiting.length > 0 && t("waitingFor", { names: waiting.map(name).join(", ") })}
      </p>
    </>
  );
}

function Modifiers({
  extra, minus, marks, name,
}: Record<"extra" | "minus" | "marks", Record<string, number>> & { name: Names }) {
  const { t } = useI18n();
  const names = (ids: string[]) => ids.map(name).join(", ");
  return (
    <>
      {Object.keys(extra).length > 0 && (
        <p className="muted">{t("extraNote", { names: names(Object.keys(extra)) })}</p>
      )}
      {Object.keys(minus).length > 0 && (
        <p className="muted">{t("minusNote", { names: names(Object.keys(minus)) })}</p>
      )}
      {Object.keys(marks).length > 0 && (
        <p className="muted">{t("markNote", { names: names(Object.keys(marks)) })}</p>
      )}
    </>
  );
}

type TallyProps = {
  ballots: Record<string, string>;
  label: Names;
  extra?: Record<string, number>;
  minus?: Record<string, number>;
  marks?: Record<string, number>;
};

function Tally({ ballots, label, extra = {}, minus = {}, marks = {} }: TallyProps) {
  const total = (choice: string, voters: string[]) =>
    Math.max(0, voters.reduce((sum, id) => sum + 1 + (extra[id] ?? 0), 0) - (minus[choice] ?? 0)) +
    (marks[choice] ?? 0);
  const groups = new Map<string, string[]>();
  for (const [voter, choice] of Object.entries(ballots)) {
    groups.set(choice, [...(groups.get(choice) ?? []), voter]);
  }
  // Метка спецкарты считается, даже если живых голосов против игрока нет
  for (const marked of Object.keys(marks)) if (!groups.has(marked)) groups.set(marked, []);
  return (
    <dl className="tally">
      {[...groups]
        .sort((a, b) => total(...b) - total(...a))
        .map(([choice, voters]) => (
          <div key={choice}>
            <dt>
              {label(choice)} <strong>{total(choice, voters)}</strong>
            </dt>
            <dd>{voters.map(label).join(", ")}</dd>
          </div>
        ))}
    </dl>
  );
}

export function Result({ result, name }: { result: VoteResult; name: Names }) {
  const { t } = useI18n();
  const label = (id: string) => (id === "yes" || id === "no" ? t(id) : name(id));
  return (
    <>
      {result.kind === "poll" ? (
        <>
          <p className="verdict">{t(result.accepted ? "pollAccepted" : "pollRejected")}</p>
          {!result.accepted && <p>{t("pollRejectedHint")}</p>}
        </>
      ) : (
        <>
          <p className="verdict" data-bad="true">
            {t("exiledIs", { name: name(result.exiled!) })}
          </p>
          {result.cancelled && <p>{t("cancelledVote")}</p>}
          <Modifiers extra={result.extra} minus={result.minus} marks={result.marks} name={name} />
          {result.byJudge && <p>{t("judgeDecided", { name: name(result.byJudge) })}</p>}
          {result.firstBallots && <p>{t(result.byLot ? "byLot" : "afterRunoff")}</p>}
        </>
      )}
      <h3>{t(result.firstBallots ? "runoffTitle" : "whoVoted")}</h3>
      <Tally ballots={result.ballots} label={label} extra={result.extra} minus={result.minus} marks={result.marks} />
      {result.firstBallots && (
        <>
          <h3>{t("firstVote")}</h3>
          <Tally ballots={result.firstBallots} label={label} extra={result.extra} minus={result.minus} marks={result.marks} />
        </>
      )}
    </>
  );
}
