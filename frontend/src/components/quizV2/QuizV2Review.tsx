"use client";

/**
 * One question, reopened from the summary (spec §9.5).
 *
 * It is a SCREEN, not a dialog over the results: it stands in the session
 * frame's own column, in the place the summary was, so a reopened question
 * is the quiz's question page again — the same top bar, the same column,
 * the same card — rather than a smaller copy of one floating above it. The
 * way back is a link at the top, where the quiz's own back links are.
 *
 * The squares already say WHICH questions went wrong. A student looking at
 * a red square wants the next thing — what the question was, what they
 * answered, and why it was not right — and until now the only way back to
 * it was to take the quiz again.
 *
 * Three decisions shape it:
 *
 * **It is the question, not a description of it.** The type's own renderer
 * draws it, locked, with the student's answer in place and the grader's
 * part marks on it, so a reopened question looks exactly like the one they
 * answered. Writing a second, flatter "review" rendering of twenty-six
 * types would be twenty-six more things to keep true.
 *
 * **The banner is the session's own** (`Feedback`): the same verdict, in
 * the same words and colours, with the explanation under it. A student
 * who skipped past it mid-quiz meets it again here rather than meeting a
 * paraphrase.
 *
 * **Nothing here can be answered.** It is the question page in read mode:
 * the same card, the same prompt, the same renderer — and none of the
 * controls a student would act with. No How sure, no Hint, no Skip, no
 * Check, no Try again, no how-to and no study-guide drawer. Every one of
 * them either does nothing on a finished quiz or promises a second attempt
 * that is no longer on offer, and a dead control is worse than none. The
 * only keys are the way back to the results and the way along the row. The
 * renderer is locked and no draft leaves it; the session is over and this
 * is a reading of it. The key is
 * shown because the session is over too (`reveal.py`: a closed question is
 * sent whole), which is also why there is no second rule here about what
 * may be drawn — what reached the browser is what a finished quiz may
 * show.
 */

import { motion } from "framer-motion";
import React from "react";

import { Icon } from "@/components/Icon";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { Tooltip } from "@/components/ui/Tooltip";
import { cn } from "@/lib/cn";
import { useMotionPresets } from "@/lib/motion";
import type { QuizV2AnswerResult, QuizV2Item, QuizV2Response } from "@/lib/quizV2/types";

import { Feedback } from "./Feedback";
import { CARD } from "./sessionPanes";
import { MARK_FILL, RETRY_CORRECT, SQUARE_WORD } from "./summaryParts";
import type { AnswerEntry } from "./summary";
import { partMarks } from "./summary";
import { rendererFor } from "./types";
import { StemBox } from "./types/TypeAText";

/**
 * The answer card as `Feedback` takes one.
 *
 * A response carries everything the banner reads except the two fields
 * that only exist for an answer in flight: `can_try_again` is false (the
 * quiz is over, so no attempt is on offer and the key may be shown) and
 * `mastery` is empty, because the summary's own meters are the record of
 * what moved and a second, per-question claim here would be a number from
 * nowhere.
 *
 * A question nobody answered has no response at all. It is drawn as the
 * skip it was, with the writer's own explanation under it — the payload
 * carries one on a closed question — so an unanswered question still
 * teaches something.
 */
export function resultOf(item: QuizV2Item, response: QuizV2Response | null): QuizV2AnswerResult {
  const written = typeof item.payload?.explanation === "string" ? item.payload.explanation : "";
  const feedback = response?.feedback;
  return {
    outcome: response?.outcome ?? "skipped",
    credit: response?.credit ?? 0,
    feedback: {
      verdict: feedback?.verdict ?? response?.outcome ?? "skipped",
      explanation: feedback?.explanation || written,
      parts: feedback?.parts ?? [],
      misconception: feedback?.misconception ?? null,
      unchecked_reason: feedback?.unchecked_reason ?? null,
    },
    key: item.key ?? {},
    mastery: { moved: false, concepts: [] },
    can_try_again: false,
  };
}

export interface QuizV2ReviewProps {
  /** The whole row the pressed square belongs to - the main round or the
   *  retry round - so the progress bar can draw every question in it and go
   *  to any of them, not only the next. */
  entries: AnswerEntry[];
  /** Which of them is being read, from 0. */
  at: number;
  /** Go to another question in the row. */
  onJump: (at: number) => void;
  onClose: () => void;
  /** The type's display name from the catalog ("Multiple choice"). */
  typeName?: string;
}

export function QuizV2Review({ entries, at, onJump, onClose, typeName }: QuizV2ReviewProps) {
  const entry = entries[at];
  const total = entries.length;
  const { item, response, n, round } = entry;
  const m = useMotionPresets();
  const result = React.useMemo(() => resultOf(item, response), [item, response]);
  const { Component, ownStem } = rendererFor(item.type);
  // The same rule as the session's: a type that places its own stem is not
  // given a second one above it.
  const stem = ownStem ? "" : String(item.payload?.stem ?? "").trim();
  const place = `${round === "retry" ? "Retry" : "Question"} ${n} of ${total}`;

  /**
   * The question takes focus, as it does in the session (A135).
   *
   * Keyed on the question, so stepping along the row lands a keyboard user
   * on the new question rather than leaving them where the last one's
   * footer was.
   */
  const heading = React.useRef<HTMLElement>(null);
  React.useEffect(() => {
    heading.current?.focus();
  }, [entry]);

  // Escape goes back to the results and the arrows walk the row — the keys
  // this screen would have if it were a dialog, kept now that it is not.
  // On the window, because this is a page: nothing here holds focus.
  React.useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") return onClose();
      if (event.key === "ArrowLeft" && at > 0) onJump(at - 1);
      if (event.key === "ArrowRight" && at < total - 1) onJump(at + 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, onJump, at, total]);

  return (
    <motion.div
      className="flex flex-col gap-4"
      data-testid="quiz-v2-review"
      data-round={round}
      initial={m.fadeUp.initial}
      animate={m.fadeUp.animate}
      transition={m.fadeUp.transition}
    >
      {/* The way back, and where in the quiz this is. A link at the top of
          the column, like every other back link in the app: the frame's own
          exit in the bar above still leaves the quiz, and these are not the
          same journey. */}
      <div className="flex items-center justify-between gap-2">
        <Button variant="link" onClick={onClose} data-testid="quiz-v2-review-back">
          ← Back to results
        </Button>
        <span className="label-micro" data-testid="quiz-v2-review-place">
          {place}
        </span>
      </div>

      <ReviewProgress entries={entries} at={at} onJump={onJump} />

      {/* The question card, as the session draws it: the same surface, the
          same stack, the same prompt. What is NOT here is everything a
          student would act with — How sure, Hint, Skip, Check, Try again,
          the how-to and the study-guide drawer. The quiz is over; an answer
          control on a finished question either does nothing or promises
          something it cannot give. */}
      <section
        ref={heading}
        tabIndex={-1}
        aria-label={`${place}, your answer`}
        className={cn(CARD, "gap-5 outline-none")}
        data-testid="quiz-v2-review-question"
      >
        <div className="flex flex-wrap items-center gap-2">
          {typeName && (
            <p className="label-micro m-0" data-testid="quiz-v2-review-type">
              {typeName}
            </p>
          )}
          {item.is_returning === true && (
            // §9.2: it was skipped and came back. Said here too, or the
            // question reads as one that was simply asked twice.
            <Chip variant="info" icon={<Icon name="clock" size={12} />} data-testid="quiz-v2-review-returning">
              Skipped earlier
            </Chip>
          )}
        </div>
        <h3
          // The question card's own prompt (`QuizV2Session`): the serif at
          // 18px/600, so a reopened question reads as the question.
          className="m-0 font-serif text-xl leading-[1.4] font-semibold text-pretty text-text [overflow-wrap:anywhere]"
          data-testid="quiz-v2-review-prompt"
        >
          {String(item.payload?.prompt ?? "")}
        </h3>

        <StemBox text={stem} />

        {/* The student's own answer, marked, with the key beside it. */}
        <Component
          // `?? {}`: every renderer reads fields off the payload, and a
          // question that arrived without one is a missing drawing, never a
          // screen that will not open.
          payload={item.payload ?? {}}
          draft={response?.answer ?? null}
          onDraft={() => undefined}
          locked
          result={{
            outcome: result.outcome,
            parts: partMarks(result.feedback.parts),
            key: result.key,
          }}
        />
      </section>

      {/* The verdict under the question, where the session's sticky bar
          puts it, and the same banner on every question: right, wrong,
          partly and never-answered all get one, so stepping through the
          quiz never leaves a question explaining itself and the next one
          silent. */}
      <Feedback
        result={result}
        attemptNumber={response?.attempt ?? 1}
        isRetry={round === "retry"}
      />

      {/* The row the session's action bar would hold, in the session's own
          order, the step keys last. The bar above goes anywhere; these two
          read the quiz through in order, which is what most of this screen
          is for. */}
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Step label="Previous" to={at - 1} at={at} total={total} onJump={onJump} />
        <Step label="Next" to={at + 1} at={at} total={total} onJump={onJump} />
      </div>
    </motion.div>
  );
}

/**
 * Every question in the round as one segment, coloured by how it went.
 *
 * The session has a progress bar and this screen lost it, which left
 * Previous and Next the only way between questions: reading question nine
 * after question two meant pressing Next seven times. The bar is back, and
 * it now says the one thing it could not while the quiz was running - the
 * RESULT. Green, amber, red and the blue skip are the summary's own colours
 * (`MARK_FILL`), so a question is the same colour here as the square that
 * opened it.
 *
 * Each segment is a button that goes there, and names its question and its
 * result on hover and to a screen reader. The one being read is taller and
 * ringed rather than a fifth colour: the colours are spoken for.
 */
function ReviewProgress({
  entries,
  at,
  onJump,
}: {
  entries: AnswerEntry[];
  at: number;
  onJump: (at: number) => void;
}) {
  return (
    <nav
      aria-label="Questions in this round"
      className="flex items-center justify-between gap-2.5"
      data-testid="quiz-v2-review-progress"
    >
      <span className="flex min-w-0 flex-1 items-center gap-1">
        {entries.map((row, i) => {
          const where = `${row.round === "retry" ? "Retry" : "Question"} ${row.n}`;
          const said = `${where}: ${SQUARE_WORD[row.mark]}`;
          return (
            // `Tooltip` wraps its child in an anchor span of its own, and
            // that span — not the button — is the row's flex child. Without
            // this the segments collapse to their content width and the bar
            // reads as a handful of dots at the left end.
            <span key={i} className="flex min-w-0 flex-1 [&>.tt-anchor]:flex [&>.tt-anchor]:min-w-0 [&>.tt-anchor]:flex-1">
            <Tooltip
              content={
                <span className="flex flex-col gap-0.5">
                  <span className="font-semibold">
                    {where} \u00b7 {SQUARE_WORD[row.mark]}
                  </span>
                  {row.name && <span className="max-w-60 text-pretty">{row.name}</span>}
                </span>
              }
            >
              <button
                type="button"
                aria-label={row.name ? `${said} \u2014 ${row.name}` : said}
                aria-current={i === at ? "true" : undefined}
                onClick={() => onJump(i)}
                // The segment is 6px of ink; the BUTTON is 24px tall, so it
                // is a real target for a finger or a stylus (A135).
                className="group flex h-6 w-full min-w-1 items-center rounded-xs outline-none"
                data-testid={`quiz-v2-review-step-${i + 1}`}
              >
                <span
                  className={cn(
                    "h-1.5 w-full rounded-full transition-[height] duration-(--dur-fast) motion-reduce:transition-none",
                    // Its verdict colour, flat: on a 6px bar the fill is the
                    // whole signal, so the squares' ink colour is not wanted.
                    row.round === "retry" && row.mark === "correct"
                      ? RETRY_CORRECT
                      : MARK_FILL[row.mark],
                    // Where the student is, in a shape rather than a colour.
                    i === at && "h-2.5 ring-2 ring-text/60",
                    "group-hover:h-2.5 group-focus-visible:ring-2 group-focus-visible:ring-accent",
                  )}
                />
              </button>
            </Tooltip>
            </span>
          );
        })}
      </span>
      <span
        className="shrink-0 text-sm whitespace-nowrap text-text-muted tabular-nums"
        data-testid="quiz-v2-review-count"
      >
        {at + 1}/{entries.length}
      </span>
    </nav>
  );
}

/** One way along the row, or nothing at its end. */
function Step({
  label,
  to,
  at,
  total,
  onJump,
}: {
  label: "Previous" | "Next";
  /** Where it goes. Outside the row, it is not drawn. */
  to: number;
  at: number;
  total: number;
  onJump: (at: number) => void;
}) {
  // An absent neighbour leaves a gap rather than a dead key.
  if (to < 0 || to > total - 1) return <span />;
  return (
    <Button
      variant="secondary"
      size="sm"
      onClick={() => onJump(to)}
      data-testid={`quiz-v2-review-${label.toLowerCase()}`}
    >
      {to < at ? `\u2190 ${label}` : `${label} \u2192`}
    </Button>
  );
}
