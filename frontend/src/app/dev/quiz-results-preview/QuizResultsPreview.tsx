"use client";

/**
 * The quiz's results screen, on hand-written answers.
 *
 * The summary is the one quiz screen that cannot be reached without
 * finishing a quiz first, which made the squares and the question a square
 * reopens the slowest thing on the feature to look at. This draws the real
 * `QuizV2Summary` in the real session frame against a finished session
 * written out here — no sign-in, no database, no model.
 *
 * Sample content is sample content (build manual §4): every prompt, answer
 * and concept below is a fixture, like BIO 201 and Maya Ellis, and none of
 * it is the seed pack's or a student's.
 */

import React from "react";

import { QuizFrame } from "@/components/quizV2/SessionLayout";
import { QuizV2Summary } from "@/components/quizV2/QuizV2Summary";
import type { QuizV2Item, QuizV2Outcome, QuizV2Response } from "@/lib/quizV2/types";

/** One answer, with everything the banner and the squares read. */
function response(
  itemId: string,
  outcome: QuizV2Outcome,
  credit: number,
  answer: Record<string, unknown>,
  explanation: string,
  extra: Partial<QuizV2Response> = {},
): QuizV2Response {
  return {
    id: `${itemId}-r${extra.round === "retry" ? "2" : "1"}`,
    item_id: itemId,
    round: "main",
    attempt: 1,
    answer,
    outcome,
    credit,
    hints_used: 0,
    time_ms: 24_000,
    grader: "deterministic",
    feedback: { verdict: outcome, explanation, parts: [] },
    ...extra,
  };
}

function item(
  id: string,
  position: number,
  type: string,
  payload: Record<string, unknown>,
  key: Record<string, unknown>,
  responses: QuizV2Response[],
  extra: Partial<QuizV2Item> = {},
): QuizV2Item {
  return {
    id,
    session_id: "qs_preview",
    position,
    type,
    difficulty: "medium",
    payload,
    key,
    recommended_ms: 60_000,
    responses,
    ...extra,
  } as QuizV2Item;
}

const ITEMS: QuizV2Item[] = [
  item(
    "i1",
    1,
    "mc",
    {
      prompt: "During which phase do homologous chromosomes pair up?",
      options: ["Prophase I", "Metaphase II", "Anaphase II", "Telophase I"],
      explanation: "Synapsis happens in prophase I, where the pairs form a tetrad.",
    },
    { correct: 0 },
    [
      response("i1", "correct", 1, { selected: [0] },
        "Right: synapsis is prophase I, and the tetrad it forms is what metaphase I then lines up."),
    ],
  ),
  item(
    "i2",
    2,
    "mc",
    {
      prompt: "How many chromosomes does each human gamete carry?",
      options: ["23", "46", "92", "22"],
      explanation: "Meiosis halves the count: 46 becomes 23 in each gamete.",
    },
    { correct: 0 },
    [
      response("i2", "wrong", 0, { selected: [1] },
        "46 is the count in a body cell. Meiosis halves it, so a gamete carries 23."),
      response("i2", "correct", 1, { selected: [0] }, "Fixed: 23, one of each pair.", {
        round: "retry",
        id: "i2-r2",
      }),
    ],
  ),
  item(
    "i3",
    3,
    "short",
    {
      prompt: "In one sentence, say why crossing over matters.",
      max_words: 40,
      explanation: "Crossing over swaps segments between homologues, so each gamete is new.",
    },
    { model_answer: "It swaps segments between homologous chromosomes, so no two gametes are alike." },
    [
      response("i3", "partial", 0.5, { text: "It mixes the chromosomes up." },
        "Half of it: the mixing is the point, but say WHAT is swapped and between which chromosomes.",
        { hints_used: 1 }),
    ],
  ),
  item(
    "i4",
    4,
    "tf",
    {
      prompt: "True or false?",
      statement: "Sister chromatids separate in anaphase I.",
      explanation: "They separate in anaphase II; anaphase I separates the homologues.",
    },
    { value: false },
    [
      response("i4", "wrong", 0, { value: true },
        "Anaphase I pulls the HOMOLOGUES apart. The sister chromatids stay together until anaphase II."),
      response("i4", "wrong", 0, { value: true },
        "Still the other way round: homologues in I, chromatids in II.", {
          round: "retry",
          id: "i4-r2",
        }),
    ],
  ),
  item(
    "i5",
    5,
    "mc",
    {
      prompt: "Which cell division produces four genetically distinct cells?",
      options: ["Mitosis", "Meiosis", "Binary fission", "Budding"],
      explanation: "Meiosis: two divisions, four cells, each one a new combination.",
    },
    { correct: 1 },
    // Nobody answered this one: the summary draws it as a skip, not a miss.
    [],
    { is_returning: true },
  ),
  item(
    "i6",
    6,
    "mc",
    {
      prompt: "Independent assortment happens at which stage?",
      options: ["Metaphase I", "Prophase II", "Interphase", "Cytokinesis"],
      explanation: "The pairs line up independently of one another at metaphase I.",
    },
    { correct: 0 },
    [
      response("i6", "correct", 1, { selected: [0] },
        "Right: each pair lines up independently, which is where the 2^23 combinations come from."),
    ],
  ),
];

// Five concepts and two exits: a middling real quiz, not a small one. The
// screen has to fit THIS on a laptop, so the preview is built from it.
const MASTERY = [
  { concept_id: "c_meiosis", name: "Meiosis", before: 0.41, after: 0.58 },
  { concept_id: "c_crossing", name: "Crossing over", before: 0.52, after: 0.52 },
  { concept_id: "c_gametes", name: "Gametes", before: 0.68, after: 0.74 },
  { concept_id: "c_phases", name: "Phases of meiosis I", before: 0.3, after: 0.46 },
  { concept_id: "c_indep", name: "Independent assortment", before: 0.61, after: 0.69 },
];

const HANDOFFS = [
  { key: "study" as const, label: "Review these in Study", href: "/study", testId: "quiz-v2-handoff-study" },
  { key: "tutor" as const, label: "Ask the Tutor about anaphase", href: "/learn", testId: "quiz-v2-handoff-tutor" },
];

const TYPE_NAMES: Record<string, string> = {
  mc: "Multiple choice",
  tf: "True or false",
  short: "Short answer",
};

export default function QuizResultsPreview() {
  return (
    <QuizFrame screen="summary" title="Meiosis: a mock quiz" exit={null}>
      <QuizV2Summary
        items={ITEMS}
        mastery={MASTERY}
        handoffs={HANDOFFS}
        onRunAgain={() => undefined}
        typeName={(type) => TYPE_NAMES[type]}
      />
    </QuizFrame>
  );
}
