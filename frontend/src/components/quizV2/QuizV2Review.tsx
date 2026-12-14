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
import { cn } from "@/lib/cn";
import { useMotionPresets } from "@/lib/motion";
import type { QuizV2AnswerResult, QuizV2Item, QuizV2Response } from "@/lib/quizV2/types";

import { Feedback } from "./Feedback";
import { CARD } from "./sessionPanes";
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
  /** The square that was pressed: its question, its answer, its place. */
  entry: AnswerEntry;
  /** How many squares its row has, for "Question 3 of 12". */
  total: number;
  onClose: () => void;
  /** Step to the square before or after this one in the same row. Absent
   *  at either end, so the key it is drawn on is simply not there. */
  onStep?: (delta: number) => void;
  /** The type's display name from the catalog ("Multiple choice"). */
  typeName?: string;
}

export function QuizV2Review({ entry, total, onClose, onStep, typeName }: QuizV2ReviewProps) {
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
      if (!onStep) return;
      if (event.key === "ArrowLeft") onStep(-1);
      if (event.key === "ArrowRight") onStep(1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, onStep]);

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
          order: the opt-out first, the step keys last. */}
      {onStep && (
        <div className="flex flex-wrap items-center justify-end gap-2">
          <Step label="Previous" delta={-1} n={n} total={total} onStep={onStep} />
          <Step label="Next" delta={1} n={n} total={total} onStep={onStep} />
        </div>
      )}
    </motion.div>
  );
}

/** One way along the row, or nothing at its end. */
function Step({
  label,
  delta,
  n,
  total,
  onStep,
}: {
  label: "Previous" | "Next";
  delta: -1 | 1;
  n: number;
  total: number;
  onStep: (delta: number) => void;
}) {
  const there = delta < 0 ? n > 1 : n < total;
  // An absent neighbour leaves a gap rather than a dead key: the row's
  // other end keeps its place because the row is `justify-between`.
  if (!there) return <span />;
  return (
    <Button
      variant="secondary"
      size="sm"
      onClick={() => onStep(delta)}
      data-testid={`quiz-v2-review-${label.toLowerCase()}`}
    >
      {delta < 0 ? `← ${label}` : `${label} →`}
    </Button>
  );
}
