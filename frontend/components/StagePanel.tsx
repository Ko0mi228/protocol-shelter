"use client";

import { describeCard } from "@/lib/cardText";
import { useI18n } from "@/lib/i18n";
import type { CardTexts, Game, RoomState } from "@/lib/types";
import { Happening } from "./Chronicle";
import { Countdown } from "./Countdown";
import { Ballot, Result } from "./VotePanel";

type Run = (action: string, fields?: object) => Promise<unknown>;
type Props = { state: RoomState; game: Game; texts: CardTexts; run: Run };

/** Что происходит сейчас, кого ждём и что можно нажать. */
export function StagePanel({ state, game, texts, run }: Props) {
  const { t } = useI18n();
  const isHost = state.you === state.hostId;
  const name = (id: string) => state.players.find((p) => p.id === id)?.name ?? "?";

  return (
    <section className="stage" data-mine={game.stage === "reveal" && game.turns[0] === state.you}>
      {state.phase === "intro" && <p>{t(isHost ? "introHost" : "introGuest")}</p>}
      {state.phase === "round" && <Round state={state} game={game} texts={texts} run={run} name={name} />}
      {state.phase === "final" && <Final game={game} name={name} />}

      {isHost && (
        <div className="host-bar">
          {game.nextAction && game.nextAction !== "epilogue" && (
            <button
              type="button"
              className={
                game.nextAction === "skip_turn" || game.nextAction === "close_vote" ? "button quiet" : "button"
              }
              onClick={() => run("next", { step: game.step })}
            >
              {t(`next_${game.nextAction}`)}
            </button>
          )}
          {state.phase === "intro" && (
            <button type="button" className="button quiet" onClick={() => run("reroll_world")}>
              {t("rerollWorld")}
            </button>
          )}
          {(state.phase === "intro" || state.phase === "final") && (
            <button type="button" className="button quiet" onClick={() => run("back_to_lobby")}>
              {t(state.phase === "intro" ? "backToLobby" : "newGame")}
            </button>
          )}
          {game.undo && (
            <button type="button" className="link" onClick={() => run("undo")}>
              {t("undoTitle")}: {t(`undo_${game.undo.label}`)}
              {game.undo.player && ` (${name(game.undo.player)})`}
            </button>
          )}
        </div>
      )}
      {state.hostClaimable && (
        <button type="button" className="button claim" onClick={() => run("claim_host")}>
          {t("claimHost")}
        </button>
      )}
    </section>
  );
}

function Round({ state, game, texts, run, name }: Props & { name: (id: string) => string }) {
  const i18n = useI18n();
  const { t, count, local } = i18n;
  const isHost = state.you === state.hostId;
  const speaker = game.turns[0];
  const mine = game.stage === "reveal" && speaker === state.you;
  const lastResult = game.results.at(-1);

  // Юристу после голосования нужна кнопка под рукой, а не на соседней вкладке
  const revote = game.powers.find((p) => p.kind === "revote" && !p.blocked);
  const last = game.log.at(-1);
  // На итоге голосования не показываем то, что сыграли ещё до него
  const fresh = game.stage === "result" ? last?.stage === "result" : game.stage !== "vote";
  const happening = last && last.round === game.round && fresh ? last : null;

  const title =
    game.stage === "vote" && game.vote?.kind === "poll"
      ? t("pollTitle")
      : game.stage === "vote" && game.vote?.runoff
        ? t("runoffTitle")
        : mine
          ? t("yourTurn")
          : game.stage === "reveal" && speaker
            ? t("speaks", { name: name(speaker) })
            : t(`stage_${game.stage!}`);

  const shown = game.lastReveal;
  const shownCard = shown && game.characters[shown.player]?.[shown.category];
  const shownText = shown && shownCard?.open && describeCard(shown.category, shownCard, texts, i18n);

  return (
    <>
      <div className="stage-head">
        <span className="muted">
          {t("roundTitle", { n: game.round })}. {t("toRemove", { n: game.toRemove })}
        </span>
        {game.timer && <Countdown timer={game.timer} />}
      </div>
      <h1>{title}</h1>
      {isHost && game.timer && (
        <div className="timer-bar">
          <button
            type="button"
            className="link"
            onClick={() => run("timer", { command: game.timer!.paused ? "resume" : "pause" })}
          >
            {t(game.timer.paused ? "resume" : "pause")}
          </button>
          <button type="button" className="link" onClick={() => run("timer", { command: "add" })}>
            {t("addTime")}
          </button>
        </div>
      )}
      {game.exiled.includes(state.you) && <p className="notice">{t("youExiled")}</p>}
      {game.canOutside && game.stage !== "vote" && (
        <div className="notice">
          <p>{t("outsideOffer")}</p>
          <div className="player-actions">
            <button type="button" className="button quiet" onClick={() => run("outside", { mood: "good" })}>
              {t("outsideGood")}
            </button>
            <button type="button" className="button danger" onClick={() => run("outside", { mood: "bad" })}>
              {t("outsideBad")}
            </button>
          </div>
        </div>
      )}
      {game.offer && (
        <div className="notice">
          <p>
            {game.offer.target === state.you
              ? t("offerIn", { name: name(game.offer.sender) })
              : t("offerOut", { name: name(game.offer.target) })}
          </p>
          {game.offer.target === state.you && (
            <div className="player-actions">
              <button type="button" className="button" onClick={() => run("answer_offer", { accept: true })}>
                {t("offerYes")}
              </button>
              <button
                type="button"
                className="button quiet"
                onClick={() => run("answer_offer", { accept: false })}
              >
                {t("offerNo")}
              </button>
            </div>
          )}
        </div>
      )}

      {game.stage === "reveal" && (
        <p role="status">
          {mine
            ? game.mustOpen
              ? t("yourTurnMust")
              : game.cardsToOpen
                ? t("yourTurnOpen", { cards: count("cards", game.cardsToOpen) })
                : t("yourTurnDone")
            : game.cardsToOpen
              ? t("speaksOpens", { cards: count("cards", game.cardsToOpen) })
              : t("speaksDone")}{" "}
          {game.turns[1] && <span className="muted">{t("nextSpeaker", { name: name(game.turns[1]) })}</span>}
        </p>
      )}
      {mine && game.cardsToOpen === 0 && (
        <button type="button" className="button" onClick={() => run("end_turn")}>
          {t("endTurn")}
        </button>
      )}
      {mine && game.effects.excused.includes(state.you) && <p className="notice">{t("excusedNote")}</p>}
      {game.effects.truce && game.stage !== "result" && <p className="notice">{t("truceNote")}</p>}
      {game.stage === "discussion" && !game.effects.truce && (
        <p>
          {t(
            game.round === 1 && Object.keys(game.characters).length === 4 ? "discussionNoVote" : "discussionHint",
          )}
        </p>
      )}

      {(game.stage === "reveal" || game.stage === "discussion") && shown && shownText && (
        // key: каждая новая карта переворачивается заново
        <div key={`${shown.player}-${shown.category}`} className="flip" role="status">
          <span className="card-label">
            {name(shown.player)}, {t(`cat_${shown.category}`).toLowerCase()}
          </span>
          <strong>{shownText.name}</strong>
          {shownText.detail && <span className="card-detail">{shownText.detail}</span>}
        </div>
      )}

      {happening && (
        <Happening key={game.log.length} entry={happening} texts={texts} name={name} />
      )}

      {game.stage === "vote" && game.vote && (
        <Ballot
          // Переголосование начинается с пустого выбора
          key={game.step}
          state={state}
          game={game}
          vote={game.vote}
          texts={texts}
          name={name}
          run={run}
        />
      )}
      {game.stage === "result" && lastResult && <Result result={lastResult} name={name} />}
      {revote && (
        <button type="button" className="button" onClick={() => run("use", { card: revote.id })}>
          {t("powerConfirm", { name: texts[revote.id] ? local(texts[revote.id]!.name) : "" })}
        </button>
      )}
    </>
  );
}

function Final({ game, name }: { game: Game; name: (id: string) => string }) {
  const { t } = useI18n();
  const { epilogue } = game;
  const gone = [...game.exiled, ...game.removed];
  // Ведущий может убрать ушедшего игрока и в финале, а история уже написана
  const out = epilogue ? (epilogue.outside?.players ?? []) : gone;
  const inside = epilogue?.inside?.players ?? Object.keys(game.characters).filter((id) => !out.includes(id));
  return (
    <>
      <h1>{t("finalTitle")}</h1>
      <p className="lead">{t("finalInside", { names: inside.map(name).join(", ") })}</p>
      {out.length > 0 && <p className="lead">{t("finalOutside", { names: out.map(name).join(", ") })}</p>}
      {!epilogue && <p className="muted">{t("finalHint")}</p>}
    </>
  );
}
