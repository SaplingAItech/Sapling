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
    views_of(text)               the same, none for a text that is its own
                                 rendering
    hidden_of(text, views) / dismissed(a, b, hidden) / coverage(runs, origin)
    / unread_tex(text, rendering) / read_runs(runs, origin, unread)
                                 the dismissals (leak.py, DISMISSALS)

Stdlib, learning.tex_plain and learning.checks (answer tokens) only, no I/O.
Dismissal (a) reads markup only inside the spans tex_plain marks as sure
(learning/tex_spans.py), and needs EVERY token of a hit to lie in markup;
(b) reads only inside those spans (Hidden.typeset).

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

from learning.checks import answer_tokens
from learning.tex_plain import Detexed, detex, folds, has_math, has_tex, read_as_math

#: the symbols that make a key with no math span look like math (with a digit)
_MATH_SYMBOLS = frozenset("=+-*/^<>≤≥≠≈√∛∜π∞→←⇒⇔↔±∓÷×·∑∏∫∂≡∝∼%!|′")
#: the longest letter run a key read as math may hold: "mod", "sin", "kJ"
_MATH_LETTER_RUN = 3
_LETTER_RUN = re.compile(r"[^\W\d_]+")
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


class Hidden(NamedTuple):
    """What the dismissals read off one text (leak.py DISMISSALS)."""

    markup: tuple[tuple[int, int], ...]  # tex_plain's markup: only inside sure spans
    typeset: tuple[tuple[int, int], ...]  # the sure spans' contents
    cover: tuple[tuple[int, int], ...]  # the source the rendered copies of `given` cover
    #: per tokenisation (answer tokens, the n-gram rule's ASCII tokens): the
    #: tokens' starts and ends, each list sorted (the tokens are apart)
    tokens: tuple[tuple[list[int], list[int]], ...]


NO_HIDDEN = Hidden((), (), (), ())
_ASCII_TOKEN = re.compile(r"[A-Za-z0-9]+")


def hidden_of(
    text: str, views: TextViews, *, toks=None, ascii_spans=None, cover: tuple = ()
) -> Hidden:
    """The dismissals' reading of `text`, from its renderings. `toks` /
    `ascii_spans`: its answer tokens and ASCII token spans, when the caller
    has them."""
    seen = views.seen
    if seen is None or not (seen.markup or seen.typeset):
        return NO_HIDDEN
    toks = answer_tokens(text) if toks is None else toks
    if ascii_spans is None:
        ascii_spans = [m.span() for m in _ASCII_TOKEN.finditer(text)]
    tokens = (
        ([t.start for t in toks], [t.end for t in toks]),
        ([a for a, _ in ascii_spans], [b for _, b in ascii_spans]),
    )
    return Hidden(seen.markup, seen.typeset, cover, tokens)


def dismissed(start: int, end: int, hidden: Hidden) -> bool:
    """A raw hit text[start:end] the rendering contradicts: (a) every token of
    it lies in markup, or (b) it lies in a sure span and wholly inside a
    rendered copy of `given` (leak.py DISMISSALS)."""
    if hidden is NO_HIDDEN:
        return False
    if _all_tokens_hidden(start, end, hidden):
        return True
    return _within(start, end, hidden.typeset) and covered(start, end, hidden.cover)


def _within(start: int, end: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    """text[start:end] lies inside one of `ranges` (sorted and apart)."""
    k = bisect_right(ranges, (start, _FAR)) - 1
    return k >= 0 and ranges[k][0] <= start and end <= ranges[k][1]


def _all_tokens_hidden(start: int, end: int, hidden: Hidden) -> bool:
    """Every token that overlaps text[start:end], in either tokenisation, lies
    wholly in markup — and there is one."""
    found = False
    for starts, ends in hidden.tokens:
        for k in range(bisect_right(ends, start), bisect_left(starts, end)):
            if not _within(starts[k], ends[k], hidden.markup):
                return False
            found = True
    return found


#: what tex_plain reads as TeX (tex_tables._TEX): a backslash, a dollar, a
#: brace, the JSON-eaten U+0008 / U+000C
_TEX_CHAR = re.compile(r"[\\${}\x08\x0c]")


def unread_tex(text: str, rendering: Detexed | None) -> list[int]:
    """Where `text` holds a character tex_plain reads as TeX outside every
    sure span (its contents, or its markup, which only sure spans hold):
    there the frontend shows the source, not tex_plain's reading. Sorted;
    empty for a text with no rendering. Dismissal (b) reads a rendered copy
    only where neither the text's copied run nor `given` holds one."""
    if rendering is None:
        return []
    ranges = sorted(rendering.typeset + rendering.markup)
    starts = [a for a, _ in ranges]
    ends: list[int] = []
    for _, b in ranges:  # the furthest end of any range starting at or before each
        ends.append(max(b, ends[-1]) if ends else b)
    unread = []
    for m in _TEX_CHAR.finditer(text):
        k = bisect_right(starts, m.start()) - 1
        if k < 0 or ends[k] <= m.start():
            unread.append(m.start())
    return unread


def read_runs(
    runs: list[tuple[int, int]], origin: list[tuple[int, int]], unread: list[int]
) -> list[tuple[int, int]]:
    """The copied `runs` (rendered coordinates) whose source holds no `unread` TeX."""
    if not unread:
        return runs
    kept = []
    for ra, rb in runs:
        sa, sb = origin[ra][0], origin[rb - 1][1]
        if bisect_left(unread, sa) == bisect_left(unread, sb):
            kept.append((ra, rb))
    return kept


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
