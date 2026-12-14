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

it("names the question by its place in the quiz, and draws it as it was asked", () => {
  render(<QuizV2Review entry={entry()} total={12} onClose={() => undefined} typeName="Multiple choice" />);
  expect(screen.getByTestId("quiz-v2-review-place")).toHaveTextContent("Question 3 of 12");
  expect(screen.getByTestId("quiz-v2-review-prompt")).toHaveTextContent(
    "During which phase do homologous chromosomes pair up?",
  );
  expect(screen.getByTestId("quiz-v2-review-type")).toHaveTextContent("Multiple choice");
});

it("gives back the verdict and the explanation, in the session's own banner", () => {
  render(<QuizV2Review entry={entry()} total={12} onClose={() => undefined} />);
  expect(screen.getByTestId("quiz-v2-feedback")).toHaveAttribute("data-outcome", "wrong");
  expect(screen.getByTestId("quiz-v2-explanation")).toHaveTextContent("Synapsis is prophase I.");
});

it("shows the student's own answer with the key beside it, and takes no new one", () => {
  render(<QuizV2Review entry={entry()} total={12} onClose={() => undefined} />);
  const chosen = screen.getByTestId("quiz-v2-option-1");
  // What they picked, still picked; the quiz is over, so pressing it again
  // must change nothing.
  expect(chosen).toHaveAttribute("aria-checked", "true");
  fireEvent.click(screen.getByTestId("quiz-v2-option-0"));
  expect(chosen).toHaveAttribute("aria-checked", "true");
});

it("explains a question nobody answered from the writer's own words, never as a miss", () => {
  render(
    <QuizV2Review
      entry={entry({ response: null, mark: "unanswered" })}
      total={12}
      onClose={() => undefined}
    />,
  );
  expect(screen.getByTestId("quiz-v2-feedback")).toHaveAttribute("data-outcome", "skipped");
  expect(screen.getByTestId("quiz-v2-explanation")).toHaveTextContent("Synapsis happens in prophase I.");
});

it("brings nothing a student would answer with: no wager, hint, skip or check", () => {
  // The quiz is over. Every one of these either does nothing or offers an
  // attempt that is no longer on offer.
  render(<QuizV2Review entry={entry()} total={12} onClose={() => undefined} onStep={() => undefined} />);
  for (const id of ["quiz-v2-wager", "quiz-v2-hint", "quiz-v2-skip", "quiz-v2-check", "quiz-v2-try-again", "quiz-v2-footer"]) {
    expect(screen.queryByTestId(id)).toBeNull();
  }
  // What is left: back to the results, and the row's two steps.
  expect(screen.getByTestId("quiz-v2-review-back")).toBeInTheDocument();
});

it("draws the question on the session's own card, so it reads as the question", () => {
  render(<QuizV2Review entry={entry()} total={12} onClose={() => undefined} />);
  const card = screen.getByTestId("quiz-v2-review-question");
  expect(card.className).toContain("card");
  expect(card).toContainElement(screen.getByTestId("quiz-v2-review-prompt"));
  // The banner is under the question, as the session's sticky bar puts it.
  expect(card.compareDocumentPosition(screen.getByTestId("quiz-v2-feedback")))
    .toBe(Node.DOCUMENT_POSITION_FOLLOWING);
});

it("comes back to the results from its own link, and from Escape", () => {
  const closed = vi.fn();
  render(<QuizV2Review entry={entry()} total={12} onClose={closed} />);
  fireEvent.click(screen.getByTestId("quiz-v2-review-back"));
  expect(closed).toHaveBeenCalledTimes(1);
  fireEvent.keyDown(window, { key: "Escape" });
  expect(closed).toHaveBeenCalledTimes(2);
});

it("stands in the column as a screen, with no dialog over the results", () => {
  // It IS the question page again, not a smaller copy floating above one.
  render(<QuizV2Review entry={entry()} total={12} onClose={() => undefined} />);
  expect(screen.queryByRole("dialog")).toBeNull();
  // And the question takes focus, as a new question does in the session.
  expect(document.activeElement).toBe(screen.getByTestId("quiz-v2-review-question"));
});

it("walks the row, and offers no step past either end", () => {
  const steps: number[] = [];
  const { rerender } = render(
    <QuizV2Review entry={entry()} total={12} onClose={() => undefined} onStep={(d) => steps.push(d)} />,
  );
  fireEvent.click(screen.getByTestId("quiz-v2-review-next"));
  fireEvent.click(screen.getByTestId("quiz-v2-review-previous"));
  expect(steps).toEqual([1, -1]);

  rerender(
    <QuizV2Review
      entry={entry({ n: 1 })}
      total={1}
      onClose={() => undefined}
      onStep={(d) => steps.push(d)}
    />,
  );
  expect(screen.queryByTestId("quiz-v2-review-next")).toBeNull();
  expect(screen.queryByTestId("quiz-v2-review-previous")).toBeNull();
});

it("says a retry is a retry, so a second look is never read as a first answer", () => {
  render(
    <QuizV2Review
      entry={entry({ round: "retry", n: 1, mark: "correct" })}
      total={2}
      onClose={() => undefined}
    />,
  );
  expect(screen.getByTestId("quiz-v2-review-place")).toHaveTextContent("Retry 1 of 2");
});
