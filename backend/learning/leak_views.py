"""The views the answer-leak detector judges a text in (spec §13 A173, #920). Pure.

learning/leak.py matches plain-text tokens. A tutor that writes rendered math
(KaTeX, `$…$`) spells an answer in source the student never sees, so leak.py
judges every text in up to three VIEWS (its module docstring, VIEWS) and this
module says how each view reads a text and a key, and which hits of the
source view the rendering contradicts:

    seen(text) -> str            the RENDERED reading: learning/tex_plain.py's
                                 rewrite with `marks` and `fold` (an
                                 emphasised capital keeps its emphasis, ASCII
                                 spellings of math are symbols)
    math_seen(text) -> str       the MATH reading of a text that holds its own
                                 math spans (a reference, a prompt)
    math_key(text) -> str        the MATH reading of a key (a final answer, an
                                 option's text): its own spans read as math;
                                 a key with none read AS IF it stood in one
                                 only when it looks like math
    looks_like_math(text)        the predicate behind that
    text_views(text) -> TextViews the emitted text's renderings, computed once
    views_of(text) / markup_of(views)
                                 the same, none for a text that is its own
                                 rendering; the markup they carry
    in_markup(text, a, b, markup) / covered(a, b, cover) / coverage(runs, origin)
                                 the two dismissals (leak.py, DISMISSALS)

Stdlib and learning.tex_plain only, no I/O.

LOOKS LIKE MATH. A key that holds no math span is read letters-apart only when
it holds a digit or a math symbol (`_MATH_SYMBOLS`: "= + - * / ^ < > ≤ ≥ ≠ √ π
∞ → …") AND every run of letters in it is at most `_MATH_LETTER_RUN` letters
long. "PV = nRT", "F = ma", "2xy", "1/2 mv^2", "2πr", "x ≥ 3", "9.8 m/s^2",
"ΔH = -92 kJ", "x ≡ 3 (mod 5)" do; "mitochondrion", "linear time", "first
order reaction", "an", "is", "O(n log n)", "90 degrees", "2 moles" do not. A
plain word is never read letters-apart, so "$a_n$" ("a", "n") and "$i s$"
("i", "s") can never state the key "an" or "is" in the math view; a word key
is matched there only where the text sets it as a word (outside a span, in
"\\text{…}").
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from typing import NamedTuple

from learning.tex_plain import Detexed, detex, folds, has_math, has_tex, read_as_math

#: the symbols that make a key with no math span look like math (with a digit)
_MATH_SYMBOLS = frozenset("=+-*/^<>≤≥≠≈√∛∜π∞→←⇒⇔↔±∓÷×·∑∏∫∂≡∝∼%!|′")
#: the longest letter run a key read as math may hold: "mod", "sin", "kJ"
_MATH_LETTER_RUN = 3
_LETTER_RUN = re.compile(r"[^\W\d_]+")
#: characters in markup that are never part of an answer token
_NO_TOKEN = frozenset(" \t\r\n\f\v\\{}$")
#: past the end of any text (a bisect key)
_FAR = 1 << 62


def seen(text: str | None) -> str:
    """`text` as rendered: the rendered view's reading of it."""
    return detex(text or "", marks=True, fold=True).text


def math_seen(text: str | None) -> str:
    """`text` read in the math view: its math spans as math, the rest as rendered."""
    return detex(text or "", marks=True, math=True, fold=True).text


def looks_like_math(text: str | None) -> bool:
    """A plain key reads as math (module docstring, LOOKS LIKE MATH)."""
    text = text or ""
    if not any(ch.isdigit() or ch in _MATH_SYMBOLS for ch in text):
        return False
    return all(len(run) <= _MATH_LETTER_RUN for run in _LETTER_RUN.findall(text))


def math_key(text: str | None) -> str:
    """A key (final answer, option text) read in the math view: its own math
    spans as math; with none, as if it stood in one when it looks like math,
    else as rendered."""
    if has_math(text):
        return math_seen(text)
    rendered = seen(text)
    return read_as_math(rendered) if looks_like_math(rendered) else rendered


def differs(text: str | None) -> bool:
    """The rendered reading of `text` may differ from `text` (it holds TeX or
    an ASCII spelling the fold rewrites): False guarantees `seen(text) == text`."""
    return has_tex(text) or folds(text)


class TextViews(NamedTuple):
    """An emitted text's renderings, computed once per text (the served scan
    slices one long text's renderings into windows)."""

    seen: Detexed | None  # the rendered view; None when it is the text itself
    math: Detexed | None  # the math view; None when the text opens no math span
    tex: bool  # the text holds TeX: the dismissals may apply


def text_views(text: str) -> TextViews:
    rendered = detex(text, marks=True, fold=True) if differs(text) else None
    math = detex(text, marks=True, math=True, fold=True) if has_math(text) else None
    return TextViews(rendered, math, has_tex(text))


_NO_VIEWS = TextViews(None, None, False)


def views_of(text: str) -> TextViews:
    """The renderings of an emitted text (none for a text that is its own)."""
    return text_views(text) if differs(text) else _NO_VIEWS


def markup_of(views: TextViews) -> tuple[tuple[int, int], ...]:
    """The markup of a text's renderings (none for a text with no rendering)."""
    return views.seen.markup if views.seen is not None else ()


def in_markup(text: str, start: int, end: int, markup: tuple[tuple[int, int], ...]) -> bool:
    """Dismissal (a): text[start:end] (a hit of the source view) holds a token
    character that lies in markup — source the rendering does not show."""
    if not markup:
        return False
    k = bisect_left(markup, (start + 1,)) - 1  # the last range starting at or before `start`
    for a, b in markup[max(k, 0) :]:
        if a >= end:
            break
        for i in range(max(a, start), min(b, end)):
            if text[i] not in _NO_TOKEN:
                return True
    return False


def coverage(
    runs: list[tuple[int, int]], origin: list[tuple[int, int]] | None
) -> tuple[tuple[int, int], ...]:
    """Dismissal (b): the source each copied run of the rendered view covers —
    per run, the union of its rendered characters' source spans, cut wherever
    a source character renders as no character of the run (a dropped or
    unknown lexeme inside the copied stretch is not covered). `origin` None:
    the rendered text is the source."""
    if origin is None:
        return tuple(runs)
    out: list[tuple[int, int]] = []
    for ra, rb in runs:
        piece: list[tuple[int, int]] = []
        for a, b in origin[ra:rb]:
            if piece and a <= piece[-1][1]:
                piece[-1] = (piece[-1][0], max(piece[-1][1], b))
            else:
                piece.append((a, b))
        out += piece
    return tuple(out)


def covered(start: int, end: int, cover: tuple[tuple[int, int], ...]) -> bool:
    """A hit text[start:end] of the source view lies wholly inside one covered
    stretch that reaches past it (the provenance rule's "reaching past").
    `cover` comes from monotone spans, so its starts and its ends never
    decrease: only the stretches that start at or before the hit and end at
    or after it are looked at, from the last one back."""
    k = bisect_right(cover, (start, _FAR)) - 1
    while k >= 0 and cover[k][1] >= end:
        a, b = cover[k]
        if a <= start and (a < start or end < b):
            return True
        k -= 1
    return False
