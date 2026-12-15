"""Spec §13 A173 (issue #920): the answer-leak detector reads LaTeX as the math
a student sees rendered.

Every reader of learning/leak.py judges TWO views and takes the union of
their hits: the text as written against the rules built from the item as
written (the detector as it was), and the text as it renders
(learning/tex_plain.py) against the rules built from the item as it renders.
Pinned here, one section per invariant of the amendment:

1. SUPERSET — whatever the detector flagged before, it still flags, under the
   same detector name whenever the raw view fires (a seeded fuzz against the
   detector with its TeX reading switched off, which is the detector as it
   was);
2. IDENTITY — with no TeX in any input the rendered view is never read, so
   verdicts and spans are the raw view's;
3. no new exception — a final answer that renders to nothing switches the
   rendered view off; a missing final answer raises as it always did;
4. served-mode provenance is judged per view;
5. rungs, H6 and every public signature are unchanged.

Then what the change is for (LaTeX spellings are detected, spans come back in
source coordinates), LaTeX that states no answer stays clean, and the accepted
over-matches are pinned.
"""

from __future__ import annotations

import inspect
import random

import pytest

from learning import leak
from learning.ladder import Rung
from learning.leak import (
    confront_text_states_answer,
    detect_leak,
    leak_spans,
    served_leaked,
    served_rules,
    served_text,
)
from learning.tex_plain import has_tex

DIFF_REF = "Differentiate term by term: the derivative of 2x^3 + 5 is 6x^2."
DIFF = dict(reference=DIFF_REF, final_answer="6x^2")
HALF = dict(reference="Solving for x gives one half. Final answer: 1/2", final_answer="1/2")
MC = dict(
    reference="Binary search needs order, so the structure is a sorted array. Final answer: a sorted array",
    final_answer="a sorted array",
    correct_option="C",
    option_text="a sorted array",
)


def _leak(text: str, *, strict: bool = False, rung: Rung = Rung.H3, **item):
    return detect_leak(emitted=text, rung=rung, strict=strict, **item)


def _served(text: str, given: str = "", **item) -> bool:
    return detect_leak(emitted=text, rung=Rung.H3, strict=True, given=given, **item).leaked


# ── what the change is for ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    "item, text",
    [
        (DIFF, r"So you get $6 \cdot x^{2}$."),
        (DIFF, r"So you get $6\,x^{2}$."),
        (DIFF, r"So you get \(6x^{2}\)."),
        (DIFF, r"So you get $$6 \times x^{2}$$"),
        (DIFF, r"So you get $\mathrm{6}\mathbf{x}^{\mathrm{2}}$."),
        (DIFF, r"So you get $\displaystyle 6\,\cdot\,x^{\,2}$."),
        (DIFF, "So you get $6 \times x^{2}$."),  # a JSON-eaten \t
        (HALF, r"It is $\frac{1}{2}$."),
        (HALF, r"It is $\dfrac{1}{2}$."),
        (HALF, r"It is $\tfrac12$."),
        (HALF, r"It is $\frac{\,1\,}{2}$."),
        (HALF, "It is $\x0crac{1}{2}$."),  # a JSON-eaten \f
        (HALF, r"It is $\left.\frac{1}{2}\right.$"),
        (HALF, r"It is ${1 \over 2}$."),
        (dict(reference="The circumference is 2πr.", final_answer="2πr"), r"So it is $2\pi r$."),
        (dict(reference="The side is √2.", final_answer="√2"), r"So it is $\sqrt{2}$."),
        (dict(reference="It factors as (x-3)^2.", final_answer="(x-3)^2"), r"It is $\left(x-3\right)^{2}$."),
        (dict(reference="g is 9.8 m/s^2.", final_answer="9.8 m/s^2"), r"$g = 9.8\,\mathrm{m/s^2}$"),
        (dict(reference="g is 9.8 m/s^2.", final_answer="9.8 m/s^2"), r"$g = 9.8\ \text{m}/\text{s}^{2}$"),
        (dict(reference="x is at most 3.", final_answer="x ≤ 3"), r"So $x \leq 3$."),
        (dict(reference="x is at most 3.", final_answer="x ≤ 3"), r"So $x \le 3$."),
        (dict(reference="x is not 3.", final_answer="x ≠ 3"), r"So $x \neq 3$."),
        (dict(reference="x is not 3.", final_answer="x ≠ 3"), r"So $x \not= 3$."),
        (dict(reference="It tends to infinity.", final_answer="x → ∞"), r"So $x \to \infty$."),
        (dict(reference="The angle is 90°.", final_answer="90 degrees"), r"It is $90^{\circ}$, 90 degrees."),
        (dict(reference="Half the mass.", final_answer="50%"), r"That is $50\%$ of it."),
        (dict(reference="The rate is ΔH.", final_answer="ΔH = -92 kJ"), r"$\Delta H = -92\ \text{kJ}$"),
        # the final answer itself in LaTeX, the text plain
        (dict(reference=r"x = $\frac{1}{2}x^2$", final_answer=r"$\frac{1}{2}x^2$"), "So it is 1/2 x^2"),
        (dict(reference=r"The area is $6 \cdot x^{2}$.", final_answer=r"$6 \cdot x^{2}$"), "So it is 6x^2."),
        (dict(reference=r"The side is $\sqrt{2}$.", final_answer=r"$\sqrt{2}$"), "So the side is √2."),
        # … and both in different LaTeX spellings
        (dict(reference=r"It is $\frac{1}{2}$.", final_answer=r"$\frac{1}{2}$"), r"So \(\dfrac{1}{2}\)."),
        (dict(reference=r"It is $6 \cdot x^{2}$.", final_answer=r"$6 \cdot x^{2}$"), r"So $6x^2$."),
    ],
)
def test_a_latex_spelling_of_the_final_answer_is_a_leak(item, text):
    assert _leak(text, **item).leaked, text
    assert _leak(text, strict=True, **item).leaked, text
    assert _served(text, **item), text
    assert leak_spans(emitted=text, given="", **item), text
    assert confront_text_states_answer(text, final_answer=item["final_answer"]), text
    assert not _leak(text, rung=Rung.H6, **item).leaked  # nothing is a leak at H6


@pytest.mark.parametrize(
    "canonical, text",
    [
        ("0.0025", r"So $2.5 \times 10^{-3}$ amps."),
        ("0.0025", r"So $2.5 \cdot 10^{-3}$ amps."),
        ("0.0025", r"So $\mathrm{2.5} \times 10^{-3}$ amps."),
        ("0.5", r"So $\mathbf{0.5}$."),
        ("1250", r"So $1{,}250$ J."),
    ],
)
def test_the_canonical_value_is_read_in_latex(canonical, text):
    item = dict(reference="The current is small.", final_answer="2.5 mA", canonical_answer=canonical)
    assert _leak(text, **item) == (True, "final_answer"), text


@pytest.mark.parametrize(
    "text",
    [
        r"That is $\frac{5}{10}$.",  # an equivalent fraction (the raw view's own LaTeX rule too)
        r"That is $\frac{\,5\,}{10}$.",
        r"That is $\tfrac{50}{100}$ of it.",
        r"That is $50\%$.",
        r"The answer is $\text{one half}$.",
    ],
)
def test_strict_mode_reads_a_numeric_answers_other_notations_in_latex(text):
    item = dict(reference="x is one half.", final_answer="0.5", canonical_answer="0.5")
    assert _leak(text, strict=True, **item).leaked, text
    assert _served(text, **item), text


def test_a_number_word_inside_a_text_wrapper_is_in_answer_position_as_rendered():
    """Served mode gates a number word on answer position, read on the text
    BEFORE it: the source has "$\\text{" there, the rendering "is "."""
    item = dict(reference="There are two.", final_answer="2", canonical_answer="2")
    text = r"The answer is $\text{two}$."
    assert _served(text, **item)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(leak, "has_tex", lambda text: False)
        assert not _served(text, **item), "the raw view alone misses it"


def test_the_ngram_rule_reads_both_views():
    reference = r"The slope of $\frac{1}{2}x^{2}$ at $x = 3$ is exactly three units per unit."
    plain_copy = "The slope of 1/2 x^2 at x = 3 is exactly three units per unit."
    latex_copy = r"The slope of \(\frac{1}{2}x^{2}\) at \(x = 3\) is exactly three units per unit."
    item = dict(reference=reference, final_answer="three units per unit")
    assert _leak(plain_copy.replace("three units per unit", "…"), **item) == (True, "ngram")
    assert _leak(latex_copy.replace("three units per unit", "…"), **item) == (True, "ngram")
    plain_item = dict(reference=plain_copy, final_answer="three units per unit")
    assert _leak(latex_copy.replace("three units per unit", "…"), **plain_item) == (True, "ngram")


KEY_C = dict(reference="x", final_answer="unrelated words here", correct_option="C")


@pytest.mark.parametrize(
    "text",
    [
        r"The answer is $\boxed{C}$.",
        r"The answer is \boxed{C}",
        r"The answer is $\mathbf{C}$.",
        r"The answer is \textbf{C}.",
        r"So: $\boxed{\text{C}}$",
        r"$\boxed{C}$",
        r"\textbf{C}",
        r"I would lean \textbf{C} here.",  # emphasis, as "**C**" is
        r"I would lean $\boxed{C}$ here.",
        r"I would lean \emph{C} here.",
        r"Go with $\text{C}$.",
        r"Option $C$ fits best.",
    ],
)
def test_the_option_rule_reads_the_key_letter_in_latex(text):
    assert _leak(text, **KEY_C) == (True, "option"), text
    assert _leak(text, strict=True, **KEY_C) == (True, "option"), text
    assert _served(text, **KEY_C), text
    assert confront_text_states_answer(text, final_answer=KEY_C["final_answer"], correct_option="C")
    assert leak_spans(emitted=text, given="", strict=True, **KEY_C)


@pytest.mark.parametrize(
    "text",
    [
        r"It needs $\text{a sorted array}$.",
        r"It needs a \textbf{sorted} \textit{array}.",
        r"It needs a $\mathrm{sorted}\ \mathrm{array}$.",
    ],
)
def test_strict_mode_reads_the_option_text_in_latex(text):
    """The correct option's text is strict mode's rule; the item's final answer
    is something else here, so only that rule can fire."""
    item = dict(KEY_C, option_text="a sorted array")
    assert _leak(text, strict=True, **item) == (True, "option"), text
    assert _served(text, **item), text
    assert not _leak(text, **item).leaked, "default mode does not read the option text"
    assert confront_text_states_answer(
        text, final_answer=item["final_answer"], correct_option="C", option_text="a sorted array"
    )


def test_an_emphasised_key_letter_is_a_pick_in_default_mode_only_as_rendered():
    item = KEY_C
    for text in (r"I would lean \textbf{C} here.", r"I would lean $\boxed{C}$ here."):
        assert _leak(text, **item) == (True, "option"), text
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(leak, "has_tex", lambda text: False)
            assert not _leak(text, **item).leaked, "the raw view alone misses it"
    assert not _leak(r"The matrix $\mathbf{C}$ here is square.", **item).leaked  # a math font is no emphasis


def test_the_option_text_in_latex_is_matched_against_a_plain_statement():
    item = dict(
        reference="It is one half of x squared. Final answer: one half x squared",
        final_answer=r"$\frac{1}{2}x^{2}$",
        correct_option="B",
        option_text=r"$\frac{1}{2}x^{2}$",
    )
    assert _leak("So you get 1/2 x^2 in the end.", strict=True, **item).leaked
    assert _served("So you get 1/2 x^2 in the end.", **item)


# ── spans come back in SOURCE coordinates ────────────────────────────────────


def test_leak_spans_of_the_rendered_view_are_source_spans():
    text = r"Think first. So it is $\frac{1}{2}$ in the end."
    spans = leak_spans(emitted=text, given="", **HALF)
    assert spans
    start, end = spans[0]
    assert text[start:end] == r"\frac{1}{2}"  # the whole construct: a cut never lands inside it
    for a, b in spans:
        assert 0 <= a < b <= len(text)


def test_the_stream_cut_lands_before_the_sentence_holding_a_latex_leak():
    from services.loop.guard import _cut_before_leak

    text = r"Think about the power rule. Then you get $6 \cdot x^{2}$ at once."
    spans = leak_spans(emitted=text, given="", strict=True, **DIFF)
    assert _cut_before_leak(text, spans) == "Think about the power rule."


def test_spans_of_both_views_are_merged_and_sorted():
    text = r"Plainly 1/2. And again $\frac{1}{2}$."
    spans = leak_spans(emitted=text, given="", **HALF)
    assert spans == sorted(set(spans))
    assert text[spans[0][0] : spans[0][1]] == "1/2"
    assert any(text[a:b] == r"\frac{1}{2}" for a, b in spans)


# ── LaTeX that does not state the answer is clean ────────────────────────────


@pytest.mark.parametrize(
    "item, text",
    [
        (DIFF, r"Recall the power rule: $\frac{d}{dx} x^n = n x^{n-1}$."),
        (DIFF, r"What is $\frac{d}{dx}\left(2x^{3}\right)$? And of the constant?"),
        (DIFF, r"Bring the exponent down: $3 \cdot 2 = \,?$ and lower the power by one."),
        (HALF, r"Compare with $\frac{3}{4}$."),
        (HALF, r"Is it more than $\frac{1}{3}$ or less than $\frac{2}{3}$?"),
        (HALF, r"Start from $2x = 1$ and isolate $x$."),
        (dict(reference="The circumference is 2πr.", final_answer="2πr"), r"The area is $A = \pi r^{2}$; what about the edge?"),
        (dict(reference="The side is √2.", final_answer="√2"), r"Try $\sqrt{3}$ and $\sqrt{a^2 + b^2}$ first."),
        (dict(reference="g is 9.8 m/s^2.", final_answer="9.8 m/s^2"), r"Use $F = ma$, with $a$ in $\mathrm{m/s^2}$."),
        (dict(reference="x is at most 3.", final_answer="x ≤ 3"), r"Is $x \geq 3$ possible? What about $x < 3$?"),
        (MC, r"Think about $O(\log n)$ lookups: what must hold for the data?"),
        (MC, r"Each step halves the range: $\frac{n}{2}, \frac{n}{4}, \dots$"),
        (MC, r"Recall $c^2 = a^2 + b^2$ from the earlier unit."),
    ],
)
def test_latex_that_does_not_state_the_answer_is_clean(item, text):
    assert has_tex(text)
    assert _leak(text, **item) == (False, "none"), text
    assert not _served(text, **item), text
    assert leak_spans(emitted=text, given="", strict=True, **item) == [], text


@pytest.mark.parametrize(
    "text",
    [
        r"Recall the power rule: $\frac{d}{dx} x^n = n x^{n-1}$.",
        r"Compare with $\frac{3}{4}$.",
        r"Try $\sqrt{3}$ first, then simplify $\left(\frac{a}{b}\right)^{2}$.",
    ],
)
def test_strict_mode_stays_clean_on_latex_without_the_answer(text):
    item = dict(reference="The slope is seven.", final_answer="7", canonical_answer="7")
    assert _leak(text, strict=True, **item) == (False, "none"), text
    assert not confront_text_states_answer(text, final_answer="7", canonical_answer="7")


# ── accepted over-matches, pinned ────────────────────────────────────────────


@pytest.mark.parametrize(
    "item, text, why",
    [
        (
            dict(reference="Turn right at the fork.", final_answer="right"),
            r"So it is $\left(x-3\right)^2$.",
            "the RAW view reads \\right as the word 'right' (as it did before A173)",
        ),
        (
            dict(reference="It is the sine.", final_answer="sin"),
            r"Recall $\sin^2 x + \cos^2 x = 1$.",
            "a function macro is its name in both views",
        ),
        (
            HALF,
            r"Compare with $\frac{1}{2x}$.",
            "brackets are no token: 1/(2x) is written 1/2x, which holds 1/2",
        ),
        (
            dict(reference="It is 12.", final_answer="12", canonical_answer="12"),
            r"Write $1\!2$ carefully.",
            "a negative thin space joins the digits, as it does on screen",
        ),
        (
            dict(reference="The frequency is ν.", final_answer="ν"),
            "Substitute.\nu = 3 is the next line.",
            "a newline before a lone 'u' is read as a JSON-eaten \\nu",
        ),
        (
            dict(reference="x", final_answer="unrelated words here", correct_option="C"),
            r"$C$ is the capacitance here.",
            "a clause-initial capital before a copula is a pick, as the plain 'C is …' is",
        ),
        (
            dict(reference="x", final_answer="unrelated words here", correct_option="A"),
            r"Let $\boxed{A}$ denote the area.",
            "a boxed capital is a pick, as '[A]' is",
        ),
    ],
)
def test_known_over_matches_of_the_latex_reading_are_pinned(item, text, why):
    """Over-matching is the safe direction and stays (the rule of
    test_known_over_matches_of_the_final_answer_rule_are_pinned): a false
    withhold costs a word, a false pass reveals the answer."""
    assert _leak(text, **item).leaked, why


@pytest.mark.parametrize(
    "item, text, why",
    [
        (
            dict(reference="The circumference is 2 π r.", final_answer="2 π r"),
            r"So it is $2\pi r$.",
            "letters keep the source's spacing: '2πr' is one word run, '2 π r' three tokens",
        ),
        (
            dict(reference="The circumference is 2πr.", final_answer="2πr"),
            r"So it is $2\pi\,r$.",
            "a thin space parts the letters: '2π r'",
        ),
        (
            dict(reference="It is the cube root of 8.", final_answer="cube root of 8"),
            r"So it is $\sqrt[3]{8}$.",
            "a notation and its reading in words (the '(g)' group of the known gaps)",
        ),
        (
            dict(reference="The matrix is C.", final_answer="unrelated words here", correct_option="C"),
            r"I would lean $\mathbf{C}$ here.",
            "a math font is not read as emphasis (a bold matrix is no pick)",
        ),
        (
            dict(reference="It takes 1250 J.", final_answer="1250 J", canonical_answer="1250"),
            r"So about $1\,250$ of them.",
            "a thin space inside a number stays a space, as the plain '1 250' does",
        ),
        (
            DIFF,
            r"\def\a#1{6#1^2} So you get $\a{x}$.",
            "a macro definition is not expanded",
        ),
    ],
)
def test_known_gaps_of_the_latex_reading_are_pinned(item, text, why):
    """Real limits of the rendered view (learning/tex_plain.py KNOWN LIMITS),
    pinned as they are today: these are NOT detected. Closing one flips its
    assertion."""
    assert not _leak(text, **item).leaked, why


# ── invariant 1: SUPERSET ────────────────────────────────────────────────────

_WORDS = (
    "the of a is so then recall think about power rule slope derivative term array sorted "
    "search half answer result equals option right left frac times text pi sqrt cdot"
).split()
_NUMBERS = ["1", "2", "3", "6", "0.5", "12", "2.5", "10", "50", "100", "1/2", "5/10"]
_TEX = [
    r"\frac{1}{2}", r"\dfrac{5}{10}", r"\frac{", "}{", "}", "{", "$", "$$", r"\(", r"\)", r"\[", r"\]",
    r"\cdot", r"\times", r"\pi", r"\sqrt{2}", r"\sqrt", r"^{2}", "^2", "_{1}", r"\left(", r"\right)",
    r"\text{", r"\textbf{C}", r"\boxed{C}", r"\mathbf{", r"\,", r"\!", r"\\", r"\quad", r"\phantom{",
    r"\begin{aligned}", r"\end{aligned}", "&", r"\leq", r"\neq", r"\%", r"\$", "\\", r"\fra",
    "\x0crac", "\times", "\neq", "\nu", "\right", "\n", "\t", " ", ".", ",", ":", "=", "(", ")",
    "x", "C", "**C**", "(C)", "6x^2", "6x", "π", "√", "²", "two", "one half", "fifty percent",
]  # fmt: skip
_ITEMS = [
    dict(reference=DIFF_REF, final_answer="6x^2"),
    dict(reference="x = 1/2", final_answer="1/2", canonical_answer="0.5"),
    dict(reference=r"x = $\frac{1}{2}$", final_answer=r"$\frac{1}{2}$", canonical_answer="0.5"),
    dict(reference="The circumference is 2πr.", final_answer="2πr"),
    dict(reference=r"The side is $\sqrt{2}$.", final_answer=r"\sqrt{2}"),
    dict(reference="It is 12.", final_answer="12", canonical_answer="12"),
    dict(reference="Turn right at the fork in the road ahead.", final_answer="right"),
    dict(**MC),
    dict(
        reference=r"The area is $6 \cdot x^{2}$, so pick it.",
        final_answer=r"$6 \cdot x^{2}$",
        correct_option="C",
        option_text=r"$6 \cdot x^{2}$",
    ),
    dict(reference="It is two.", final_answer="2", canonical_answer="2", correct_option="A", option_text="two"),
]
_GIVENS = ["", "Differentiate 2x^3 + 5 term by term.", r"Simplify $\frac{1}{2}x^{2} + 2x$ and state x = 1/2 or not."]


def _fuzz_text(rng: random.Random) -> str:
    pool = [_WORDS, _WORDS, _NUMBERS, _TEX, _TEX]
    pieces = [rng.choice(rng.choice(pool)) for _ in range(rng.randint(1, 18))]
    if rng.random() < 0.5:  # plant an item's answer, as written or re-spelled
        answer = rng.choice(_ITEMS)["final_answer"]
        pieces.insert(rng.randrange(len(pieces) + 1), rng.choice([answer, f"${answer}$", f"\\text{{{answer}}}"]))
    return rng.choice(["", " "]).join(pieces) if rng.random() < 0.3 else " ".join(pieces)


def _all_readers(text: str, item: dict, given: str) -> dict:
    """Every reader's answer for one (text, item, given)."""
    out = {}
    for strict in (False, True):
        out["detect", strict] = detect_leak(emitted=text, rung=Rung.H3, strict=strict, **item)
        out["served", strict] = detect_leak(emitted=text, rung=Rung.H0, strict=strict, given=given, **item)
        out["spans", strict] = leak_spans(emitted=text, given=given, strict=strict, **item)
    out["compiled"] = served_leaked(served_text(text, given), served_rules(**item))
    out["confront"] = confront_text_states_answer(
        text, **{k: v for k, v in item.items() if k != "reference"}
    )
    return out


def _superset(now, before, key) -> None:
    if key[0] in ("detect", "served"):
        if before.leaked:
            assert now == before, (key, now, before)  # still flagged, the same detector
    elif key[0] == "spans":
        assert set(before) <= set(now), (key, now, before)
        assert now == sorted(set(now))
    else:
        assert now or not before, key


def test_seeded_fuzz_everything_flagged_before_is_still_flagged(monkeypatch):
    """SUPERSET. "Before" is the detector with its TeX reading switched off
    (`has_tex` False everywhere): by IDENTITY (below) that is the detector as
    it was, rule for rule."""
    rng = random.Random(920)
    cases = [(_fuzz_text(rng), rng.choice(_ITEMS), rng.choice(_GIVENS)) for _ in range(1500)]
    now = [_all_readers(*case) for case in cases]
    monkeypatch.setattr(leak, "has_tex", lambda text: False)
    added = 0
    for case, got in zip(cases, now, strict=True):
        before = _all_readers(*case)
        for key, value in before.items():
            _superset(got[key], value, key)
        added += got["detect", False].leaked and not before["detect", False].leaked
    assert added > 20, "the fuzz never reached the rendered view"


def test_spans_of_every_fuzzed_text_lie_inside_the_source():
    rng = random.Random(173)
    for _ in range(800):
        text, item, given = _fuzz_text(rng), rng.choice(_ITEMS), rng.choice(_GIVENS)
        for a, b in leak_spans(emitted=text, given=given, strict=True, **item):
            assert 0 <= a < b <= len(text), (text, a, b)


# ── invariant 2: IDENTITY ────────────────────────────────────────────────────

_PLAIN_TEXTS = [
    "So you get 6x^2.",
    "The answer is C.",
    "It is 1/2, or one half; fifty percent of it.",
    "Use 0.1, 10⁻³ here. 2πr and √2 too.",
    "A base case stops it.\nTry writing one.\n\nWhy?",
    "Is it x - 3^2? (C) **C** 'C' a, b or c",
    "",
]
_PLAIN_ITEMS = [i for i in _ITEMS if not any(has_tex(v) for v in i.values())]


def test_with_no_tex_anywhere_the_rendered_view_is_never_read(monkeypatch):
    """IDENTITY: no input holds TeX, so no text is ever rendered and no second
    rule set is built — every verdict and span is the raw view's, exactly."""

    def never(*args, **kwargs):
        raise AssertionError("the rendered view was read")

    expected = [
        _all_readers(text, item, given)
        for text in _PLAIN_TEXTS
        for item in _PLAIN_ITEMS
        for given in _GIVENS[:2]
    ]
    monkeypatch.setattr(leak, "detex", never)
    monkeypatch.setattr(leak, "_rendered_hits", lambda st, rules: never() if st.tex or rules.tex is not rules.raw else [])
    got = [
        _all_readers(text, item, given)
        for text in _PLAIN_TEXTS
        for item in _PLAIN_ITEMS
        for given in _GIVENS[:2]
    ]
    assert got == expected
    for text in _PLAIN_TEXTS:
        prepared = served_text(text, _GIVENS[1])
        assert prepared.tex is None and prepared.origin is None
    for item in _PLAIN_ITEMS:
        rules = served_rules(**item)
        assert rules.tex is rules.raw


def test_a_seeded_fuzz_of_plain_text_is_the_raw_view(monkeypatch):
    rng = random.Random(34)
    plain = [w for w in _WORDS + _NUMBERS + ["x", "C", "(C)", "6x^2", "π", "two", ".", ",", "=", "^2"]]
    cases = []
    for _ in range(400):
        text = " ".join(rng.choice(plain) for _ in range(rng.randint(1, 16)))
        assert not has_tex(text)
        cases.append((text, rng.choice(_PLAIN_ITEMS), _GIVENS[rng.randrange(2)]))
    now = [_all_readers(*case) for case in cases]
    monkeypatch.setattr(leak, "has_tex", lambda text: False)
    assert now == [_all_readers(*case) for case in cases]


# ── invariant 3: no new exception ────────────────────────────────────────────


@pytest.mark.parametrize("final_answer", [r"\quad", r"\left", r"\displaystyle", r"\phantom{x}", r"\text"])
def test_a_final_answer_that_renders_to_nothing_switches_the_rendered_view_off(final_answer, monkeypatch):
    """The raw final answer has a token (the macro's name), the rendered one
    none: the rendered view finds nothing, and nothing new is raised."""
    item = dict(reference="x", final_answer=final_answer)
    rules = served_rules(**item)
    assert rules.tex is None
    name = final_answer.strip("\\").partition("{")[0]
    text = rf"Use ${final_answer} 6x^{{2}}$ and the word {name}."
    got = _all_readers(text, item, "")
    monkeypatch.setattr(leak, "has_tex", lambda text: False)
    assert got == _all_readers(text, item, "")  # the raw view alone


@pytest.mark.parametrize("final_answer", [None, "", "   ", "...", "$$", r"\(\)", "{}", "$ $"])
def test_a_missing_final_answer_raises_as_it_always_did(final_answer):
    for call in (
        lambda: detect_leak(reference="x", emitted="y", rung=Rung.H3, final_answer=final_answer),
        lambda: detect_leak(reference="x", emitted="y", rung=Rung.H6, final_answer=final_answer),
        lambda: leak_spans(emitted="y", reference="x", final_answer=final_answer, given=""),
        lambda: served_rules(reference="x", final_answer=final_answer),
        lambda: confront_text_states_answer("y", final_answer=final_answer),
    ):
        with pytest.raises(ValueError, match="A34"):
            call()


def test_the_option_text_is_read_in_strict_mode_only():
    """Default mode ignores `option_text` (detect_leak's docstring): it is
    not rendered there either, whatever it holds."""
    item = dict(reference="x", final_answer="unrelated words here", correct_option="C")
    rules = leak._rules("x", "y", None, "C", False, r"$\frac{1}{2}$")
    assert rules.tex is rules.raw
    assert not _leak("It is 1/2.", option_text=r"$\frac{1}{2}$", **item).leaked
    assert _leak("It is 1/2.", strict=True, option_text=r"$\frac{1}{2}$", **item) == (True, "option")
    assert not _leak("It is 1/2.", option_text=12, **item).leaked  # not read, so not a TypeError


def test_a_bad_correct_option_raises_as_it_always_did():
    with pytest.raises(ValueError, match="not one option letter"):
        detect_leak(reference="x", emitted="y", rung=Rung.H3, final_answer=r"$\frac{1}{2}$", correct_option="CD")


@pytest.mark.parametrize(
    "text",
    ["\\", "$", r"\frac{", r"\frac{1}{", "{" * 500, "}" * 500, r"\fra", "\x0c\x08\t\r\n", r"\begin{", r"\sqrt[", "\\" * 99],
)
def test_malformed_tex_never_raises_in_any_reader(text):
    for item in _ITEMS:
        _all_readers(text, item, text)
        _all_readers("So it is 1/2.", dict(item, reference=item["reference"] + text), "")


# ── invariant 4: provenance is judged per view ───────────────────────────────

G = dict(reference="g'(x) = 6x + 2 has two nonzero terms. Final answer: 2.", final_answer="2", canonical_answer="2")
G_PLAIN = "After differentiating g(x) = 3x^2 + 2x, how many nonzero terms does g'(x) have?"
G_LATEX = r"After differentiating $g(x) = 3x^{2} + 2x$, how many nonzero terms does $g'(x)$ have?"


@pytest.mark.parametrize("given", [G_PLAIN, G_LATEX])
@pytest.mark.parametrize(
    "text",
    [
        "What is the derivative of the first term, 3x^2?",  # the plain copy
        r"What is the derivative of the first term, $3x^{2}$?",  # the same in LaTeX
        r"What is the derivative of the first term, \(3x^2\)?",
        r"Start from $g(x) = 3x^{2} + 2x$ and differentiate each term.",
        "Start from g(x) = 3x^2 + 2x and differentiate each term.",
    ],
)
def test_a_copy_of_the_given_expression_is_no_leak_in_either_spelling(given, text):
    """The item's own expression holds the answer's "2". Copied from `given` —
    as written or re-spelled in LaTeX, from a plain or a LaTeX prompt — it is
    no leak, exactly as the plain copy of the plain prompt is."""
    assert detect_leak(emitted=text, rung=Rung.H3, strict=True, **G).leaked, "outside served mode it is"
    assert not _served(text, given=given, **G), text
    assert leak_spans(emitted=text, given=given, strict=True, **G) == []


@pytest.mark.parametrize("given", [G_PLAIN, G_LATEX])
@pytest.mark.parametrize(
    "text",
    [
        "The answer is 2.",
        r"The answer is $2$.",
        r"There are $\mathbf{2}$ nonzero terms.",
        r"So $g'(x) = 6x + 2$ has $\text{two}$ nonzero terms.",
        r"It equals $\text{two}$.",
    ],
)
def test_a_statement_of_the_answer_beside_the_given_expression_still_leaks(given, text):
    assert _served(text, given=given, **G), text


def test_the_rendered_view_is_judged_against_the_given_text_as_rendered():
    """A plain reply against a LaTeX prompt: the raw view sees no copy (the
    prompt's tokens are "frac", "x", "2"), the rendered view does — and a
    hit one view exempts and the other does not is a hit (SUPERSET: it was
    one before)."""
    item = dict(reference="The slope is the variable itself. Final answer: x", final_answer="x")
    given = r"Differentiate $\frac{x}{2}$ with respect to $t$."
    text = "Start with x/2 here."
    prepared = served_text(text, given)
    assert prepared.tex is not None and prepared.tex.runs and not prepared.runs
    rules = served_rules(**item)
    assert leak._view_hits(prepared, rules.raw), "the raw view: no copy, so a hit"
    assert not leak._rendered_hits(prepared, rules), "the rendered view: a copy of the prompt"
    assert _served(text, given=given, **item), "the union keeps the raw view's hit"
    # the same reply against the prompt in plain text was, and is, no leak
    assert not _served(text, given="Differentiate x/2 with respect to t.", **item)


def test_a_macro_respelling_of_a_plain_given_expression_is_still_the_raw_views_hit():
    """The union's known limit, pinned (SUPERSET keeps what was flagged): the
    prompt says "x/2" in plain text and the reply re-spells it "\\frac{x}{2}".
    The rendered view reads a copy; the raw view reads the tokens "frac", "x",
    "2" — no copy — and its hit on the final answer "x" stands, as it did
    before A173. A brace-only re-spelling keeps the plain tokens and is a copy
    in both views (the test above)."""
    item = dict(reference="The slope is the variable itself. Final answer: x", final_answer="x")
    given = "Differentiate x/2 with respect to t."
    text = r"Start with $\frac{x}{2}$ here."
    prepared = served_text(text, given)
    rules = served_rules(**item)
    assert leak._view_hits(prepared, rules.raw) and not leak._rendered_hits(prepared, rules)
    assert _served(text, given=given, **item)
    assert not _served("Start with x/2 here.", given=given, **item)


# ── invariant 5: signatures, rungs ───────────────────────────────────────────


def test_public_signatures_are_unchanged():
    assert str(inspect.signature(detect_leak)) == (
        "(*, reference: 'str', emitted: 'str', rung: 'Rung', final_answer: 'str', "
        "canonical_answer: 'str | None' = None, correct_option: 'str | None' = None, "
        "strict: 'bool' = False, option_text: 'str | None' = None, "
        "given: 'str | None' = None) -> 'LeakVerdict'"
    )
    assert str(inspect.signature(leak_spans)) == (
        "(*, emitted: 'str', reference: 'str', final_answer: 'str', given: 'str', "
        "canonical_answer: 'str | None' = None, correct_option: 'str | None' = None, "
        "strict: 'bool' = False, option_text: 'str | None' = None) -> 'list[tuple[int, int]]'"
    )
    assert str(inspect.signature(confront_text_states_answer)) == (
        "(text: 'str', *, final_answer: 'str', canonical_answer: 'str | None' = None, "
        "correct_option: 'str | None' = None, option_text: 'str | None' = None) -> 'bool'"
    )
    assert list(inspect.signature(served_rules).parameters) == [
        "reference", "final_answer", "canonical_answer", "correct_option", "option_text",
    ]  # fmt: skip
    assert all(
        p.kind is inspect.Parameter.KEYWORD_ONLY for p in inspect.signature(served_rules).parameters.values()
    )
    assert list(inspect.signature(served_text).parameters)[:2] == ["text", "given"]
    assert list(inspect.signature(served_leaked).parameters) == ["st", "rules"]


@pytest.mark.parametrize("rung", list(Rung))
def test_only_h6_is_exempt_at_every_rung(rung):
    text = r"So you get $6 \cdot x^{2}$."
    assert _leak(text, rung=rung, **DIFF).leaked is (rung < Rung.H6)
    assert detect_leak(emitted=text, rung=rung, strict=True, given="", **DIFF).leaked is (rung < Rung.H6)
