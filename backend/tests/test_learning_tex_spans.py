"""Spec §13 A173, round 3: learning/tex_spans.py — where a text's math spans
are, which of them the frontend certainly typesets, and the conservative KaTeX
grammar that decides it, pinned to the frontend's KaTeX through
tests/fixtures/katex_visibility.json (scripts/katex_visibility.py).

A leak-detector dismissal reads only markup inside a SURE span, so a span
taken for sure that the frontend shows as source would hide a visible answer.
Every test here is on that side: what is sure must be typeset.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from learning.tex_signatures import SIGNATURES
from learning.tex_spans import math_spans, typesets
from learning.tex_tables import _HIDDEN_ARG
from scripts import katex_visibility as kv

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "katex_visibility.json").read_text())


def _spans(text: str) -> list[tuple[str, bool, bool]]:
    """Each span as (its content, closed, sure)."""
    return [(text[s.start : s.end], s.closed, s.sure) for s in math_spans(text)]


# ── PAIRING ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "text, expected",
    [
        ("So $x$ and $y$.", [("x", True, True), ("y", True, True)]),
        ("So $$x$$ here.", [("x", True, True)]),
        ("$a$$b$", [("a$$b", True, False)]),  # a run closes only a run of its own length
        (r"$P$\frac{3}{4}$$\dfrac{1}{2}$", [("P", True, True), (r"\dfrac{1}{2}$", False, False)]),  # the frontend reads the lone "$$" as text; here all after it is in doubt
        (r"It costs \$5, so $x$.", [("x", True, True)]),  # an escaped dollar opens nothing
        (r"$a\$b$ c$", [("a\\", True, False), (" c", True, True)]),  # inside math "\$" closes
        ("It costs $5.\n\nThen pay $6.", [("6.", False, False)]),  # never across a blank line
        ("It costs $5.\n\nSo $x$.", [("x", True, True)]),
        ("So $x\ny$ here.", [("x\ny", True, False)]),  # over two lines: in doubt
        ("Open $x + y", [("x + y", False, False)]),  # open to the end of the last paragraph
        (r"So \(x\) and \[y\].", [("x", True, False), ("y", True, False)]),  # math, never sure
        ("", []),
    ],
)
def test_math_spans_pair_as_remark_math_does(text, expected):
    assert _spans(text) == expected


# ── SURE ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "text",
    [
        r"Code: `$\phantom{42}$` ok",  # a code span anywhere
        "~~~\n$x$\n~~~",  # a fence
        "$$\n$x$\n$$",  # a math block
        "$$ x\n\n$y$",  # a math block opened with text after its fence
        "<!--\n\n-->\nq $x$",  # an HTML block
        "Note :d[$x$] here",  # a directive's label
    ],
)
def test_a_construct_that_moves_later_spans_puts_the_whole_text_in_doubt(text):
    assert not any(s.sure for s in math_spans(text))


@pytest.mark.parametrize(
    "text",
    [
        "$x$ in | a table",
        "|-|-|\n$x$",
        "$x$ and <b>bold</b>",
        "See [it](u) and $x$",
        "![a]($x$) and $y$",
        "[a]: /u\n$x$",
        "At www.x.co and $x$",
        "At http://x.co and $x$",
        "    $x$ indented",
        r"\(y\) then $x$",
        r"$$a$$ \$ $x$",
        "$a\n- b$ $x$ $",  # a span over lines: the frontend may end the paragraph sooner
    ],
)
def test_a_doubt_in_the_paragraph_leaves_its_spans_unsure(text):
    assert all(not s.sure for s in math_spans(text)), _spans(text)


def test_a_doubt_reaches_only_its_own_paragraph():
    text = "$x$ in | a table\n\nThen $y$ here."
    assert [s.sure for s in math_spans(text)] == [False, True]


@pytest.mark.parametrize(
    "text",
    ["So $a|b|$ here.", "So $a<b$ here.", r"So $\left(x\right)$, then $y$.", "1. Then $x$.\n2. And $y$."],
)
def test_math_and_plain_prose_stay_sure(text):
    assert all(s.sure for s in math_spans(text)), _spans(text)


# ── TYPESETS ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "content",
    [
        r"\frac{1}{2}", r"x^{2}_{1}", r"f'(x)", r"\left( \frac{a}{b} \right)", r"\sqrt[3]{x}", r"\text{m/s}",
        r"\begin{aligned} a &= 1 \\[2pt] b &= 2 \end{aligned}", r"a \\[2pt] b", r"\phantom{42}", r"a\hspace{2em}b",
        r"\textcolor{red}{x}", r"6\kern2mu x", r"x = 4 % a comment", r"{1 \over 2}", r"x \pmod{5}", r"\not=",
        r"\mathbf{A}", r"\R", r"\norm{x}",
    ],
)  # fmt: skip
def test_what_katex_typesets_is_known(content):
    assert typesets(content)


@pytest.mark.parametrize(
    "content",
    [
        r"\vspace{42}", r"\label{42}", r"x \tag{8}", r"\hspace{42}", r"\textcolor{42}{x}", r"\kern 42",
        r"\left( x", r"x^1^2", r"a & b", r"{a \\ b}", r"\foo", r"x\over^2", r"{1\over 2\over 3}",
        r"\genfrac{}{}{}{}{1}{2}", r"\frac\,2", r"\sum\limits_i", "#", "{x % c}", "}", r"\mod",
    ],
)  # fmt: skip
def test_anything_in_doubt_is_not_typeset(content):
    assert not typesets(content)


def test_typesets_reads_display_math_too():
    assert typesets(r"\begin{aligned} a \end{aligned}", display=True)
    assert not typesets(r"\tag{8}", display=True)  # needs a display KaTeX the grammar does not vouch for


# ── the fixture: tex_tables and tex_signatures agree with the frontend's KaTeX ─


def test_the_fixture_is_current():
    """scripts/katex_visibility.py regenerates the fixture; a change to the
    tables or the probes without a re-run fails here."""
    words = sorted(set(SIGNATURES) | kv._markup_names() | set(_HIDDEN_ARG))
    assert sorted(FIXTURE["words"]) == words
    assert all(FIXTURE["words"][w]["tex"] == kv._probe(w) for w in words)
    assert [(h["what"], h["tex"], h["secret"]) for h in FIXTURE["hidden"]] == kv.HIDDEN
    assert [u["tex"] for u in FIXTURE["unsupported"]] == kv.UNSUPPORTED
    fuzz = [(t, False) for t in kv._fuzz(3000, 920)] + [(t, True) for t in kv._fuzz(600, 173)]
    fuzz += [(t, False) for t in kv.EDGES]
    assert [(f["tex"], f["display"]) for f in FIXTURE["fuzz"]] == fuzz
    assert FIXTURE["katex"].startswith("0.18.")


def test_every_signature_parses_in_katex():
    bad = [w for w in SIGNATURES if not FIXTURE["words"][w]["ok"]]
    assert bad == []


def test_no_markup_name_is_shown():
    """A control word tex_plain marks as markup renders without its name."""
    shown = [
        w
        for w in kv._markup_names()
        if FIXTURE["words"][w]["ok"] and w in FIXTURE["words"][w]["visible"].replace(" ", "")
    ]
    assert shown == []


def test_what_tex_plain_takes_for_hidden_is_hidden():
    for h in FIXTURE["hidden"]:
        assert h["ok"], h
        assert h["secret"] not in h["visible"], h


def test_what_katex_does_not_support_is_neither_hidden_nor_typeset():
    """B2/B3: \\vspace and \\label are shown with their argument; nothing
    the frontend's KaTeX rejects is read as typeset."""
    assert "vspace" not in _HIDDEN_ARG and "label" not in _HIDDEN_ARG
    for u in FIXTURE["unsupported"]:
        assert not u["ok"], u
        assert not typesets(u["tex"]), u


def test_what_the_grammar_typesets_katex_parses():
    """The grammar is conservative: over the recorded fuzz (and the edges an
    independent fuzz once found), True never meets a KaTeX parse error."""
    sure = [f for f in FIXTURE["fuzz"] if typesets(f["tex"], f["display"])]
    assert [f for f in sure if not f["ok"]] == []
    assert len(sure) > 500, "the fuzz never reached the grammar's True"


# ── linear time ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "text",
    [
        "$" * 200_000,
        "$x$ " * 50_000,
        "a $ b " * 40_000,
        "$$" + "x " * 100_000,
        "\\(" * 100_000,
        "$x$\n\n" * 40_000,
        "$a\n" * 50_000,
        "$" + "{" * 30_000 + "$",
        "$" + r"\left(" * 20_000 + "$",
        "| $x$ " * 30_000,
    ],
    ids=["dollars", "pairs", "unpaired", "open-display", "tex-openers", "paragraphs", "lines", "braces", "lefts", "table"],
)
def test_math_spans_stay_linear(text):
    started = time.perf_counter()
    math_spans(text)
    assert time.perf_counter() - started < 3.0
