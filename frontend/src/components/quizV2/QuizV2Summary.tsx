"use client";

/**
 * The end of a quiz (Phase 3 step 14; spec §9.5).
 *
 * The result, the two counts the result does not carry, the mastery rows,
 * the next step the server suggests, and the one action. It brings no page
 * padding, width or title of its own: the session frame supplies the
 * column and the TopBar names the quiz.
 *
 * **It is two columns on a desktop, and it fits.** As one tall stack it ran
 * past the fold on an ordinary laptop as soon as a quiz touched four or
 * five concepts — and a student scrolling to find out how they did is
 * reading the screen twice. The column is 1120px wide and the stack used a
 * third of it, so the room was already there: what HAPPENED (the result and
 * the two counts) on the left, what it MOVED (the meters and the next step)
 * on the right, the action under both. A narrow window keeps the single
 * stack, in the same order.
 *
 * **Each fact is said once.** The result is one sentence over the squares
 * ("9 correct · 1 partly · 2 missed"), counted from the same main-round
 * answers the squares draw. There is no second score beside it.
 *
 * **It reports, it does not congratulate.** A summary that says "Great
 * job!" after 34 of 50 is talking past the student. The numbers are the
 * praise when they are good, and when they are not, the next step is more
 * use than a compliment.
 *
 * **Every number is the main round's** (`summary.ts`). Counting the retry
 * would have the quiz mark its own homework; the retries get their own
 * amber squares and a clause in the sentence instead, because "2 missed, 2
 * fixed on retry" is worth saying and is not the same claim as getting them
 * right first time.
 */

import { motion } from "framer-motion";
import React from "react";

import { MiniStat } from "@/components/MiniStat";
import { CtaLink } from "@/components/ui/HandoffLink";
import type { HandoffCta } from "@/lib/learningHandoffs";
import { useMotionPresets } from "@/lib/motion";
import type { QuizV2Item, QuizV2MasteryChange } from "@/lib/quizV2/types";

import { Raised } from "./kit";
import { QuizV2Review } from "./QuizV2Review";
import { AnswerSquares, MasteryRow, useSettled } from "./summaryParts";
import type { AnswerEntry } from "./summary";
import { answersLine, leveledUp, mainEntries, retryEntries, tally } from "./summary";

export interface QuizV2SummaryProps {
  /** The finished quiz's questions, each with its answers from both rounds. */
  items: QuizV2Item[];
  /** §9.5's meters. Supplied by the caller: they are the learner model's,
   *  not something a client may compute. */
  mastery?: QuizV2MasteryChange[];
  /** §19.3.6: the next steps the BACKEND decided this result earns, built
   *  into labels by `learningHandoffs.quizSummaryCtas`. An empty list is a
   *  real answer: when nothing became evidence there is none to offer. */
  handoffs?: HandoffCta[];
  /** "Run it again": a new quiz built the same way. */
  onRunAgain?: () => void;
  /** A type's display name from the catalog, for a reopened question. */
  typeName?: (type: string) => string | undefined;
}

/** A section of the stack: a hairline, its name, then its content.
 *
 *  The hairline closes the section above it, which in two columns would be
 *  a rule hanging over the top of the right-hand one — so it is drawn only
 *  where the sections really do stack, below the fold-in breakpoint. */
const SECTION = "flex flex-col gap-2 border-t border-t-border pt-4 lg:border-t-0 lg:pt-0";

export function QuizV2Summary({
  items,
  mastery = [],
  handoffs = [],
  onRunAgain,
  typeName,
}: QuizV2SummaryProps) {
  const m = useMotionPresets();
  const t = tally(items);
  const settled = useSettled();
  const titleId = React.useId();
  const main = React.useMemo(() => mainEntries(items), [items]);
  const retries = React.useMemo(() => retryEntries(items), [items]);
  // The square a student opened, as a place in its row rather than a copy
  // of it: stepping to the next question is then one number, and a reopened
  // question is always the one the row holds now.
  const [open, setOpen] = React.useState<{ round: "main" | "retry"; at: number } | null>(null);
  const row = open?.round === "retry" ? retries : main;
  const shown: AnswerEntry | null = open ? (row[open.at] ?? null) : null;

  // A reopened question REPLACES the summary in the frame's column rather
  // than floating over it: it is the quiz's own question page again, under
  // the same top bar, and its own link brings the results back. A dialog
  // would have made the question a smaller copy of the page it came from.
  if (shown && open) {
    return (
      <QuizV2Review
        // The whole row, not the one question: its progress bar draws every
        // question in the round and goes straight to any of them.
        entries={row}
        at={open.at}
        typeName={typeName?.(shown.item.type)}
        onClose={() => setOpen(null)}
        onJump={(next) => setOpen((now) => (now && row[next] ? { round: now.round, at: next } : now))}
      />
    );
  }

  return (
    <motion.div
      className="flex flex-col gap-6"
      data-testid="quiz-v2-summary"
      initial={m.fadeUp.initial}
      animate={m.fadeUp.animate}
      transition={m.fadeUp.transition}
    >
      <div className="grid gap-6 lg:grid-cols-2 lg:items-start lg:gap-8">
      {/* `contents` until the fold-in: on one column the five pieces are
          the grid's own items, so the action can be ordered last among
          them. Side by side they are two stacks. */}
      <div className="contents lg:col-start-1 lg:row-start-1 lg:flex lg:min-w-0 lg:flex-col lg:gap-6">
      <section
        aria-labelledby={titleId}
        className="flex flex-col gap-3"
        data-testid="quiz-v2-summary-score"
      >
        <div className="flex flex-col gap-1">
          <h2 id={titleId} className="h-serif m-0 text-2xl text-text">
            Quiz complete
          </h2>
          <p className="m-0 text-md text-text-dim" data-testid="quiz-v2-squares-caption">
            {answersLine(t)}
          </p>
        </div>
        <AnswerSquares
          marks={main}
          retryMarks={retries}
          onPick={(entry) =>
            setOpen({
              round: entry.round,
              at: (entry.round === "retry" ? retries : main).indexOf(entry),
            })
          }
        />
      </section>

      <div className="card grid grid-cols-2">
        <div className="contents" data-testid="quiz-v2-summary-hints">
          <MiniStat label="Hints used" value={t.hintsUsed} />
        </div>
        {/* The last tile in the card: the card's own edge closes it. */}
        <div className="contents [&>div]:border-r-0" data-testid="quiz-v2-summary-skipped">
          <MiniStat label="Skipped and returned" value={t.returned} />
        </div>
      </div>

      {/* What the quiz MOVED, beside what happened in it. */}
      </div>
      <div className="contents lg:col-start-2 lg:row-start-1 lg:flex lg:min-w-0 lg:flex-col lg:gap-6">
      {mastery.length > 0 && (
        <section aria-label="Mastery" className={SECTION}>
          <h3 className="label-micro m-0">Mastery</h3>
          <div
            // Tied to the WINDOW, not to a row count: the screen has to
            // fit a 768px laptop and a 1440px monitor, and a fixed cap
            // either scrolls on the first or wastes the second. Past what
            // fits, the ROWS scroll and the page does not — the result
            // above them is what the student came for.
            className="flex max-h-[40vh] flex-col overflow-y-auto"
            data-testid="quiz-v2-summary-mastery"
          >
            {mastery.map((change) => (
              <MasteryRow
                key={change.concept_id}
                name={change.name}
                before={change.before}
                after={change.after}
                leveled={leveledUp(change.before, change.after)}
                conceptId={change.concept_id}
                settled={settled}
                testid={`quiz-v2-summary-mastery-${change.concept_id}`}
              />
            ))}
          </div>
        </section>
      )}

      {handoffs.length > 0 && (
        <section aria-label="What next" className={SECTION}>
          <h3 className="label-micro m-0">What next</h3>
          <div className="flex flex-wrap gap-2" data-testid="quiz-v2-summary-handoffs">
            {/* The app's one hand-off link (`ui/HandoffLink`): a real link,
                so it opens in a new tab like every other exit to a surface. */}
            {handoffs.map((cta) => (
              <CtaLink key={cta.key} cta={cta} />
            ))}
          </div>
        </section>
      )}

      {/* "Run it again" is the one primary: a student who finished a quiz
          and is still here usually wants another. The way out is the frame's
          exit, in the bar above, so it is not said again here.

          It sits under the two counts, at the foot of the left-hand stack,
          where the eye already is once the result has been read — and last
          of all on a phone, after the meters, which is the order the screen
          has always had. */}
      {onRunAgain && (
        <div className="flex flex-wrap items-center gap-2">
          <Raised
            tone="accent"
            fill="solid"
            onClick={onRunAgain}
            data-testid="quiz-v2-summary-run-again"
          >
            Run it again
          </Raised>
        </div>
      )}
      </div>
      </div>
    </motion.div>
  );
}
