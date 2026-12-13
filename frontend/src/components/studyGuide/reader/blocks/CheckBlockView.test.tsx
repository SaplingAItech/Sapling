// @vitest-environment jsdom
/**
 * The check block shows the answer the guide holds for it, and nothing it
 * remembers by itself: a question rewritten under the same id is unanswered.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/studyGuide/api", () => ({ answerCheck: vi.fn() }));

import { ToastProvider } from "@/components/ToastProvider";
import { answerCheck } from "@/lib/studyGuide/api";
import type { CheckBlock, GuideDetail } from "@/lib/studyGuide/types";

import { ReaderProvider, type Reader } from "../ReaderContext";
import { fixtureGuide } from "../readerFixture";
import { CheckBlockView } from "./CheckBlockView";

const BLOCK: CheckBlock = {
  type: "check",
  id: "s1-i8",
  question: "How many times does the body run?",
  options: [
    { id: "a", text: "3" },
    { id: "b", text: "4" },
  ],
  correct_id: "b",
  explain_correct: "0, 2, 4 and 6 pass the test.",
  explain_incorrect: null,
  concept: "Loops",
};

function view(guide: GuideDetail, block: CheckBlock, update: Reader["update"] = () => {}) {
  const reader: Reader = {
    userId: "u1",
    guide,
    mode: "read",
    generating: false,
    rewriting: null,
    update,
    regenerateBlock: () => {},
    askTutor: async () => {},
    tutorBusy: false,
  };
  return (
    <ToastProvider>
      <ReaderProvider value={reader}>
        <CheckBlockView block={block} />
      </ReaderProvider>
    </ToastProvider>
  );
}

afterEach(cleanup);

describe("the check block", () => {
  it("marks the picked option as checked when it is the correct one", () => {
    render(view(fixtureGuide({ answers: { "s1-i8": { option_id: "b", correct: true } } }), BLOCK));
    const picked = screen.getByTestId("guide-check-option-s1-i8-b");
    expect(picked).toHaveAttribute("aria-checked", "true");
    expect(picked).toHaveAccessibleName(/correct answer/);
    expect(screen.getByTestId("guide-check-option-s1-i8-a")).toHaveAttribute("aria-checked", "false");
  });

  it("forgets the answer when the question under its id is replaced", () => {
    const answered = fixtureGuide({ answers: { "s1-i8": { option_id: "b", correct: true } } });
    const { rerender } = render(view(answered, BLOCK));
    expect(screen.getByTestId("guide-check-result-s1-i8")).toHaveTextContent("Correct. 0, 2, 4 and 6 pass the test.");

    // The guide was rewritten: same id, a new question, no answer on record.
    const rewritten: CheckBlock = { ...BLOCK, question: "What does range(3) yield?", correct_id: null, explain_correct: null };
    rerender(view(fixtureGuide({ answers: {} }), rewritten));

    expect(screen.getByText("What does range(3) yield?")).toBeInTheDocument();
    expect(screen.queryByTestId("guide-check-result-s1-i8")).not.toBeInTheDocument();
    expect(screen.getByTestId("guide-check-option-s1-i8-b")).toHaveAttribute("aria-checked", "false");
    expect(screen.getByTestId("guide-check-option-s1-i8-b")).not.toHaveAccessibleName(/correct answer/);
  });
});

describe("a wrong answer", () => {
  it("invites another try", () => {
    render(view(fixtureGuide({ answers: { "s1-i8": { option_id: "a", correct: false } } }), BLOCK));
    expect(screen.getByTestId("guide-check-result-s1-i8")).toHaveTextContent("Pick another answer to try again.");
  });

  it("leaves every option pickable, so the next pick is graded", async () => {
    const mocked = vi.mocked(answerCheck);
    mocked.mockResolvedValue({
      correct: true,
      correct_id: "b",
      explanation: "0, 2, 4 and 6 pass the test.",
      // The server keeps the first answer: a retry is graded, not counted.
      counted: false,
      mastery: null,
    });
    const update = vi.fn();
    const answered = fixtureGuide({ answers: { "s1-i8": { option_id: "a", correct: false } } });
    render(view(answered, BLOCK, update));

    await userEvent.click(screen.getByTestId("guide-check-option-s1-i8-b"));

    await waitFor(() => expect(mocked).toHaveBeenCalledWith("u1", answered.id, "s1-i8", "b"));
    expect(update).toHaveBeenCalledTimes(1);
  });

  it("does not re-send the option already shown", async () => {
    const mocked = vi.mocked(answerCheck);
    mocked.mockClear();
    render(view(fixtureGuide({ answers: { "s1-i8": { option_id: "a", correct: false } } }), BLOCK));

    await userEvent.click(screen.getByTestId("guide-check-option-s1-i8-a"));

    expect(mocked).not.toHaveBeenCalled();
  });
});
