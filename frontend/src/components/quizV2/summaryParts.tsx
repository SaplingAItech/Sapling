"use client";

/**
 * The summary's two drawn pieces: the answer squares and a concept's meter.
 *
 * Split out of `QuizV2Summary` because each is a small drawing with one
 * rule of its own, and the summary's own job is the order they go in.
 *
 * Neither is decoration. A student reaching this screen has one question,
 * "did that work?", and each of these answers a different half of it: which
 * questions went how, and where each concept moved.
 */

import { motion, type Variants } from "framer-motion";
import React from "react";

import { ConceptNode } from "@/components/graph/ConceptNode";
import { Icon } from "@/components/Icon";
import { Chip } from "@/components/ui/Chip";
import { Tooltip } from "@/components/ui/Tooltip";
import { cn } from "@/lib/cn";
import { MOTION } from "@/lib/designTokens";
import { TIER_LABEL, tierFor } from "@/lib/graph/nodeStyle";
import { useMotionPresets } from "@/lib/motion";
import { usePrefersReducedMotion } from "@/lib/usePrefersReducedMotion";

import { VerdictBadge } from "./kit";
import type { AnswerEntry, AnswerMark } from "./summary";

export type { AnswerEntry, AnswerMark } from "./summary";

/** How long the meters wait before they grow: the screen's own entrance
 *  (`--dur`), so a gain is seen arriving on a screen that is already there. */
export const SETTLE_MS = MOTION.duration.base * 1000;

/**
 * False until the screen's entrance is over, true after: a meter's gain is
 * drawn at nothing first so that its arrival is seen. Under reduced motion
 * there is nothing to wait for: it is true from the first paint, so a bar is
 * drawn at its final width and never transitions.
 */
export function useSettled(): boolean {
  const reduced = usePrefersReducedMotion();
  const [late, setLate] = React.useState(false);
  React.useEffect(() => {
    if (reduced) return undefined;
    const timer = window.setTimeout(() => setLate(true), SETTLE_MS);
    return () => window.clearTimeout(timer);
  }, [reduced]);
  return reduced || late;
}

/** The app's verdict colours: green is right, amber is partly, red is wrong.
 *  Shared with the review page's progress bar, so one question is the same
 *  colour wherever it is drawn. */
export const MARK_FILL: Record<AnswerMark, string> = {
  correct: "bg-positive text-text-on-fill",
  partial: "bg-warn text-text-on-fill",
  wrong: "bg-state-struggle text-text-on-fill",
  // An unanswered question is not a wrong one, and colouring it red would
  // tell a student they got something wrong that they never attempted. The
  // app's info blue, which is the colour it uses for things that are so
  // rather than good or bad, and the skip glyph says the same in a shape.
  unanswered: "bg-info text-text-on-fill",
};

/** A fix in the retry round is the in-progress amber, so it never reads as a
 *  first-time right answer. */
export const RETRY_CORRECT = "bg-state-progress text-text-on-fill";

/** The verdict as a label reads it: a capital, because it opens the phrase
 *  after the dash ("Question 3 - Partly right") and is read as a name for
 *  the result rather than as part of a sentence. */
export const SQUARE_WORD: Record<AnswerMark, string> = {
  correct: "Right",
  partial: "Partly right",
  wrong: "Wrong",
  unanswered: "Not answered",
};

/**
 * Every question as one square, in the order they were asked.
 *
 * Reading twelve squares is faster than reading twelve rows, and the SHAPE
 * of the run is the thing a student actually wants: three wrong in a row
 * near the end is a different story from three scattered.
 *
 * The retry round sits after a divider rather than mixed in: those are
 * second attempts at questions already counted, and blending them would
 * let the quiz mark its own homework.
 *
 * Colour is never the only signal: each square carries a mark (a check, a
 * cross, a half-filled circle, or nothing for an unanswered one) and says
 * what it is on hover and to a screen reader.
 *
 * **A square names its question and opens it.** Pointing at one says which
 * question it is, in the question's own words — "Question 3" alone sends a
 * student counting squares to find the one they are looking at — and
 * pressing it opens that question back up (`onPick`). With no `onPick` the
 * row is the drawing it always was: images, not controls, because a square
 * that looks pressable and is not is worse than one that never offered.
 */
export function AnswerSquares({
  marks,
  retryMarks = [],
  onPick,
}: {
  marks: AnswerEntry[];
  retryMarks?: AnswerEntry[];
  /** Open the question a square stands for. Absent: the row is a drawing. */
  onPick?: (entry: AnswerEntry) => void;
}) {
  // The house staggered list: the squares arrive in the order the questions
  // were asked, and all at once under reduced motion.
  const m = useMotionPresets();
  return (
    <motion.div
      role="group"
      aria-label="Your answers"
      className="flex flex-wrap items-center gap-1"
      data-testid="quiz-v2-squares"
      variants={m.list.container}
      initial="hidden"
      animate="shown"
    >
      {marks.map((entry, i) => (
        <Square key={i} entry={entry} variants={m.list.item} onPick={onPick} />
      ))}
      {retryMarks.length > 0 && (
        <span aria-hidden="true" className="mx-1 w-px self-stretch bg-border-strong" />
      )}
      {retryMarks.map((entry, i) => (
        <Square key={`r${i}`} entry={entry} variants={m.list.item} onPick={onPick} />
      ))}
    </motion.div>
  );
}

/** "Question 3: wrong", and the question itself when it has a name. */
function labelOf(entry: AnswerEntry): string {
  const where = `${entry.round === "retry" ? "Retry " : "Question "}${entry.n}`;
  const said = `${where} – ${SQUARE_WORD[entry.mark]}`;
  return entry.name ? `${said} — ${entry.name}` : said;
}

function Square({
  entry,
  variants,
  onPick,
}: {
  entry: AnswerEntry;
  variants: Variants;
  onPick?: (entry: AnswerEntry) => void;
}) {
  const { mark, n, round, name } = entry;
  const retry = round === "retry";
  const label = labelOf(entry);
  const testid = `quiz-v2-square-${retry ? "retry-" : ""}${n}`;
  const look = cn(
    "grid size-6 place-items-center rounded-xs",
    retry && mark === "correct" ? RETRY_CORRECT : MARK_FILL[mark],
  );
  const glyph = (
    <>
      {mark === "correct" && <Icon name="art-check" size={14} />}
      {mark === "wrong" && <Icon name="x" size={12} />}
      {mark === "unanswered" && <Icon name="skip" size={12} />}
      {mark === "partial" && (
        // The quiz's one half-filled circle, in the square's own ink.
        <VerdictBadge verdict="partial" size={14} className="text-current" />
      )}
    </>
  );

  if (!onPick) {
    return (
      <motion.span
        role="img"
        aria-label={label}
        title={label}
        data-testid={testid}
        className={look}
        variants={variants}
      >
        {glyph}
      </motion.span>
    );
  }
  return (
    // The hover label is the house tooltip rather than `title`: it says the
    // question's own words, which a 6px square cannot, and it is shown on
    // keyboard focus too — a student tabbing the row gets the same label a
    // student with a mouse does.
    <Tooltip
      content={
        <span className="flex flex-col gap-0.5">
          <span className="font-semibold">
            {retry ? "Retry" : "Question"} {n} – {SQUARE_WORD[mark]}
          </span>
          {name && <span className="max-w-60 text-pretty">{name}</span>}
        </span>
      }
    >
      <motion.button
        type="button"
        aria-label={label}
        data-testid={testid}
        onClick={() => onPick(entry)}
        className={cn(
          look,
          // A control, so it shows it is one: the house focus ring, and a
          // lift on hover that the flat squares beside it do not have.
          "cursor-pointer transition-transform duration-(--dur-fast) hover:-translate-y-0.5",
          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
        )}
        variants={variants}
      >
        {glyph}
      </motion.button>
    </Tooltip>
  );
}

/**
 * One concept's meter, before and after.
 *
 * The bar is the house one (a 6px track) drawn in two pieces: where the
 * student WAS in the accent, what this quiz ADDED in a lighter green, so the
 * gain is visible as its own thing. A single bar sliding from 55% to 60%
 * shows a number changing; two segments show what the quiz was worth.
 *
 * 100% fills it completely (§9.5): a bar that never quite reaches the end
 * tells a mastered student they are not.
 *
 * `before` and `after` are the server's shown mastery, never computed here,
 * and the tier's name is the knowledge map's own (`tierFor`, `TIER_LABEL`).
 */
export function MasteryRow({
  name,
  before,
  after,
  leveled = false,
  conceptId,
  settled = true,
  testid,
}: {
  name: string;
  before: number;
  after: number;
  leveled?: boolean;
  /** Seeds the concept's blob; without it the row draws no blob. */
  conceptId?: string;
  /** False draws the gain at nothing, so it can grow into place. */
  settled?: boolean;
  testid?: string;
}) {
  const base = Math.max(0, Math.min(before, after));
  const gain = Math.max(0, after - before);
  const beforePct = Math.round(before * 100);
  const afterPct = Math.round(after * 100);
  const delta = Math.round((after - before) * 100);
  const tier = tierFor(after);
  return (
    <div className="flex flex-col gap-1.5 py-2" data-testid={testid}>
      <div className="flex items-center gap-2">
        {conceptId && (
          <ConceptNode
            size={20}
            mastery={after}
            tier={tier}
            courseColor="var(--sap-500)"
            nodeId={conceptId}
          />
        )}
        <span className="min-w-0 flex-1 truncate text-md font-semibold text-text">{name}</span>
        {leveled && (
          <Chip variant="accent" data-testid="quiz-v2-leveled">
            Leveled up
          </Chip>
        )}
        <span className="text-md font-semibold text-text tabular-nums">{afterPct}%</span>
      </div>
      <div
        role="progressbar"
        aria-label={`${name}: ${beforePct}% to ${afterPct}%`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={afterPct}
        className="relative h-1.5 overflow-hidden rounded-full bg-bg-soft"
      >
        {/* Runtime: the two segments are the data. */}
        <span className="absolute inset-y-0 left-0 bg-accent" style={{ width: `${base * 100}%` }} />
        <span
          className="absolute inset-y-0 bg-sap-300 transition-[width] duration-(--dur-slower) ease-(--ease-out)"
          style={{ left: `${base * 100}%`, width: settled ? `${gain * 100}%` : "0%" }}
        />
      </div>
      <div className="flex items-center justify-between gap-2 text-sm text-text-muted">
        <span>
          {TIER_LABEL[tier]} · was {beforePct}%
        </span>
        {delta === 0 ? (
          // Owner decision (takeover §10b): a concept that did not move says
          // so, rather than leaving a gap that reads as a missing number.
          <Chip data-testid="quiz-v2-steady">Steady</Chip>
        ) : (
          <span
            // Never red: mastery going down is decay or a wrong answer,
            // both ordinary, and alarm styling teaches avoidance.
            className={cn(
              "font-semibold tabular-nums",
              delta > 0 ? "text-positive" : "text-text-muted",
            )}
          >
            {delta > 0 ? `+${delta} pts` : `−${-delta} pts`}
          </span>
        )}
      </div>
    </div>
  );
}
