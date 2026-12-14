// @vitest-environment jsdom
/**
 * A question reopened from the summary.
 *
 * What is worth pinning is that it gives back the three things the squares
 * cannot: the question as it was asked, the student's own answer with the
 * key beside it, and the verdict banner with the explanation under it. Plus
 * the one rule that matters more than any of them — nothing here can be
 * answered a second time.
 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import React from "react";
import { afterEach, expect, it, vi } from "vitest";

import type { QuizV2Item, QuizV2Response } from "@/lib/quizV2/types";

vi.mock("@/lib/usePrefersReducedMotion", () => ({ usePrefersReducedMotion: () => true }));

import { QuizV2Review } from "./QuizV2Review";
import type { AnswerEntry } from "./summary";

afterEach(() => cleanup());

const ITEM = {
  id: "i1",
  session_id: "s1",
  position: 1,
  type: "mc",
  difficulty: "medium",
  payload: {
    prompt: "During which phase do homologous chromosomes pair up?",
    options: ["Prophase I", "Metaphase II"],
    explanation: "Synapsis happens in prophase I.",
  },
  key: { correct: 0 },
  recommended_ms: 60_000,
} as unknown as QuizV2Item;

const WRONG = {
  id: "r1",
  item_id: "i1",
  round: "main",
  attempt: 1,
  answer: { selected: [1] },
  outcome: "wrong",
  credit: 0,
  hints_used: 0,
  time_ms: 20_000,
  grader: "deterministic",
  feedback: { verdict: "wrong", explanation: "Synapsis is prophase I.", parts: [] },
} as unknown as QuizV2Response;

function entry(over: Partial<AnswerEntry> = {}): AnswerEntry {
  return {
    item: ITEM,
    response: WRONG,
    mark: "wrong",
    n: 3,
    round: "main",
    name: "During which phase do homologous chromosomes pair up?",
    ...over,
  };
}

/** A row of twelve, the third one being read: what the bar draws. */
function row(over: Partial<AnswerEntry> = {}): AnswerEntry[] {
  return Array.from({ length: 12 }, (_, i) =>
    entry({ n: i + 1, mark: i === 2 ? "wrong" : "correct", ...(i === 2 ? over : {}) }),
  );
}

/** The screen as the summary mounts it: a row, and where in it. */
function view(props: Partial<React.ComponentProps<typeof QuizV2Review>> = {}) {
  return (
    <QuizV2Review
      entries={row()}
      at={2}
      onJump={() => undefined}
      onClose={() => undefined}
      {...props}
    />
  );
}

it("names the question by its place in the quiz, and draws it as it was asked", () => {
  render(view({ typeName: "Multiple choice" }));
  expect(screen.getByTestId("quiz-v2-review-place")).toHaveTextContent("Question 3 of 12");
  expect(screen.getByTestId("quiz-v2-review-prompt")).toHaveTextContent(
    "During which phase do homologous chromosomes pair up?",
  );
  expect(screen.getByTestId("quiz-v2-review-type")).toHaveTextContent("Multiple choice");
});

it("gives back the verdict and the explanation, in the session's own banner", () => {
  render(view());
  expect(screen.getByTestId("quiz-v2-feedback")).toHaveAttribute("data-outcome", "wrong");
  expect(screen.getByTestId("quiz-v2-explanation")).toHaveTextContent("Synapsis is prophase I.");
});

it("shows the student's own answer with the key beside it, and takes no new one", () => {
  render(view());
  const chosen = screen.getByTestId("quiz-v2-option-1");
  // What they picked, still picked; the quiz is over, so pressing it again
  // must change nothing.
  expect(chosen).toHaveAttribute("aria-checked", "true");
  fireEvent.click(screen.getByTestId("quiz-v2-option-0"));
  expect(chosen).toHaveAttribute("aria-checked", "true");
});

it("explains a question nobody answered from the writer's own words, never as a miss", () => {
  render(view({ entries: row({ response: null, mark: "unanswered" }) }));
  expect(screen.getByTestId("quiz-v2-feedback")).toHaveAttribute("data-outcome", "skipped");
  expect(screen.getByTestId("quiz-v2-explanation")).toHaveTextContent("Synapsis happens in prophase I.");
});

it("brings nothing a student would answer with: no wager, hint, skip or check", () => {
  // The quiz is over. Every one of these either does nothing or offers an
  // attempt that is no longer on offer.
  render(view());
  for (const id of ["quiz-v2-wager", "quiz-v2-hint", "quiz-v2-skip", "quiz-v2-check", "quiz-v2-try-again", "quiz-v2-footer"]) {
    expect(screen.queryByTestId(id)).toBeNull();
  }
  // What is left: back to the results, and the row's two steps.
  expect(screen.getByTestId("quiz-v2-review-back")).toBeInTheDocument();
});

it("draws the question on the session's own card, so it reads as the question", () => {
  render(view());
  const card = screen.getByTestId("quiz-v2-review-question");
  expect(card.className).toContain("card");
  expect(card).toContainElement(screen.getByTestId("quiz-v2-review-prompt"));
  // The banner is under the question, as the session's sticky bar puts it.
  expect(card.compareDocumentPosition(screen.getByTestId("quiz-v2-feedback")))
    .toBe(Node.DOCUMENT_POSITION_FOLLOWING);
});

it("comes back to the results from its own link, and from Escape", () => {
  const closed = vi.fn();
  render(view({ onClose: closed }));
  fireEvent.click(screen.getByTestId("quiz-v2-review-back"));
  expect(closed).toHaveBeenCalledTimes(1);
  fireEvent.keyDown(window, { key: "Escape" });
  expect(closed).toHaveBeenCalledTimes(2);
});

it("stands in the column as a screen, with no dialog over the results", () => {
  // It IS the question page again, not a smaller copy floating above one.
  render(view());
  expect(screen.queryByRole("dialog")).toBeNull();
  // And the question takes focus, as a new question does in the session.
  expect(document.activeElement).toBe(screen.getByTestId("quiz-v2-review-question"));
});

it("walks the row, and offers no step past either end", () => {
  const went: number[] = [];
  const { rerender } = render(view({ onJump: (to) => went.push(to) }));
  fireEvent.click(screen.getByTestId("quiz-v2-review-next"));
  fireEvent.click(screen.getByTestId("quiz-v2-review-previous"));
  expect(went).toEqual([3, 1]);

  rerender(view({ entries: [entry({ n: 1 })], at: 0, onJump: (to) => went.push(to) }));
  expect(screen.queryByTestId("quiz-v2-review-next")).toBeNull();
  expect(screen.queryByTestId("quiz-v2-review-previous")).toBeNull();
});

it("brings the progress bar back: every question, in its own result colour", () => {
  // The session has one and this screen lost it, which left Next the only
  // way to question nine.
  render(view());
  const bar = screen.getByTestId("quiz-v2-review-progress");
  expect(bar).toBeInTheDocument();
  expect(screen.getAllByTestId(/^quiz-v2-review-step-\d+$/)).toHaveLength(12);
  expect(screen.getByTestId("quiz-v2-review-count")).toHaveTextContent("3/12");
  // Each segment says which question it is and how it went.
  expect(screen.getByTestId("quiz-v2-review-step-3")).toHaveAccessibleName(
    /Question 3 – Wrong/,
  );
  expect(screen.getByTestId("quiz-v2-review-step-1")).toHaveAccessibleName(/Question 1 – Right/);
  // The one being read is the current one, said to a screen reader too.
  expect(screen.getByTestId("quiz-v2-review-step-3")).toHaveAttribute("aria-current", "true");
  expect(screen.getByTestId("quiz-v2-review-step-1")).not.toHaveAttribute("aria-current");
});

it("goes straight to any question from the bar, not only to the next one", () => {
  const went: number[] = [];
  render(view({ onJump: (to) => went.push(to) }));
  fireEvent.click(screen.getByTestId("quiz-v2-review-step-9"));
  fireEvent.click(screen.getByTestId("quiz-v2-review-step-1"));
  expect(went).toEqual([8, 0]);
});

it("colours a segment by its result, so the bar reads as the quiz went", () => {
  render(view({ entries: [
    entry({ n: 1, mark: "correct" }),
    entry({ n: 2, mark: "partial" }),
    entry({ n: 3, mark: "wrong" }),
    entry({ n: 4, mark: "unanswered" }),
  ], at: 0 }));
  const fill = (n: number) =>
    screen.getByTestId(`quiz-v2-review-step-${n}`).querySelector("span")!.className;
  expect(fill(1)).toContain("bg-positive");
  expect(fill(2)).toContain("bg-warn");
  expect(fill(3)).toContain("bg-state-struggle");
  // Skipped is the app's info blue: not a miss, and not a blank either.
  expect(fill(4)).toContain("bg-info");
});

it("says a retry is a retry, so a second look is never read as a first answer", () => {
  render(view({
    entries: [entry({ round: "retry", n: 1, mark: "correct" }), entry({ round: "retry", n: 2 })],
    at: 0,
  }));
  expect(screen.getByTestId("quiz-v2-review-place")).toHaveTextContent("Retry 1 of 2");
});
