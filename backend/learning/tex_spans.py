"""Where a text's math spans are, and which of them the frontend certainly
typesets (spec §13 A173, round 3). Pure, stdlib only.

    math_spans(text) -> list[MathSpan]
    typesets(content, display=False) -> bool

PAIRING — the ONE reading of a text's math spans, shared by learning/
tex_plain.py (its rendered and math views), the leak detector's dismissals
(learning/leak.py, DISMISSALS) and so the served scan. It follows
remark-math, which the chat renders with (MarkdownChat.tsx):

- a run of dollars opens a span; the next run of the SAME length closes it,
  escaped or not (inside math a backslash does not escape a dollar); before
  the opener, "\\$" is an escaped literal dollar and opens nothing;
- "\\(" … "\\)" and "\\[" … "\\]" are spans too (the frontend rewrites them to
  dollars; the tutor's turn is canonicalised to dollars before it is scanned);
- a span never crosses a paragraph (a blank line). An opener whose paragraph
  ends before a closer is a literal character, and the scan goes on after
  it; an opener with no closer in the LAST paragraph is an OPEN span to the
  end of the text (a streamed text may still close it).

SURE. A span is `sure` only when every one of these holds, so that the
frontend certainly sets exactly this span as math and KaTeX certainly
typesets it (anything else is "in doubt", and in doubt nothing in the span is
taken to be hidden — the leak detector then reads all of it as shown):

- it is closed, delimited by "$" or "$$", on one line, and holds no "\\$";
- the text holds none of what can move a span in a way this reading does not
  follow, anywhere: a backtick or "~~~" (code is never math), a line whose one
  dollar run is two or more dollars long (a "$$" math block, which runs over
  blank lines), a line that starts with "<" after any indent, quote or list
  marker (an HTML block), a directive's label or attributes (":name[" or
  ":name{");
- its paragraph (blank-line bounded) holds none of: a span over several lines
  (the frontend also ends a paragraph at a list item, a quote, a heading),
  an indented line (code), a table's delimiter row, an unescaped "\\(" or "\\["
  (the frontend's rewrite of those is not mirrored here), "\\$" next to a "$$"
  (that rewrite reads it otherwise), and, outside math, a "|", a "<" that
  opens a tag or an autolink, "](" or "![" or "]:" (a link destination, an
  image, a reference definition), "http" or "www." (a bare URL);
- `typesets(content)`: KaTeX parses it (the grammar below).

TYPESETS — a conservative grammar of what KaTeX 0.18 parses with the
frontend's options (strict "ignore", its macros): every control word is in
`SIGNATURES` and gets the arguments its signature names (a braced group or one
token; a colour KaTeX accepts; a length with a unit KaTeX accepts; an
environment this module knows, begun and ended in order; a delimiter after
"\\left" / "\\right" / "\\middle", the two balanced in their group); braces
balance; no double superscript or subscript; "&" only inside an environment,
"\\\\" only there or at the top of the span (never inside a group); no "#"; at
most one "\\over" per group, never with a script on it. Anything it does not
know is False. tests/fixtures/katex_visibility.json (scripts/
katex_visibility.py, run against the frontend's KaTeX) pins `SIGNATURES` to
what KaTeX parses, and tests/test_learning_tex_spans.py replays that run's
fuzz record against the grammar: True must never meet a KaTeX parse error.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from typing import NamedTuple

from learning.tex_signatures import (
    ARGUMENT_WORDS,
    COLOUR,
    DELIMITER_SYMBOLS,
    DELIMITER_WORDS,
    ENVIRONMENTS,
    LENGTH,
    SIGNATURES,
    TEXT_SYMBOLS,
    TEXT_WORDS,
)


class MathSpan(NamedTuple):
    start: int  # the content's start
    end: int  # the content's end (the text's end for an open span)
    closed: bool
    sure: bool  # module docstring, SURE
    opener: tuple[int, int]  # the opening delimiter's source range
    closer: tuple[int, int] | None  # the closing delimiter's, None when open


_TOKEN = re.compile(r"\\[\s\S]|\$+")
_DOLLARS = re.compile(r"\$+")
_BLANK_LINE = re.compile(r"\n[ \t]*\n")
_TEX_CLOSERS = {"\\(": "\\)", "\\[": "\\]"}
_TEX_OPENER = re.compile(r"(?<!\\)(?:\\\\)*\\[(\[]")
#: anywhere in the text, a construct that can move every later span: a code
#: span or fence, a "$$" math block (a line with one dollar run, of two or
#: more), an HTML block, a directive's label or attributes
_TEXT_DOUBT = re.compile(
    r"`|~~~|^[^$\n]*\${2,}[^$\n]*$|^[ \t>*+\-\d.)]*<|:[A-Za-z][\w-]*[\[{]", re.M
)
#: in a paragraph, outside math: a table cell, an HTML tag or autolink, a link
#: destination, an image, a reference definition, a bare URL
_PARAGRAPH_DOUBT = re.compile(r"\||<[A-Za-z/!?]|\]\(|!\[|\]:|http|www\.")
#: in a paragraph, anywhere: indented code, a table's delimiter row
_LINE_DOUBT = re.compile(r"^(?: {4}| {0,3}\t)[ \t]*\S|^[ \t]*(?=[ \t|:-]*\|)(?=[ \t|:-]*-)[ \t|:-]+$", re.M)
#: the deepest group nesting the grammar reads before it says "in doubt"
_MAX_NESTING = 40


def _paragraph_ends(text: str) -> list[int]:
    """Where each blank line starts: a span never reaches past one."""
    return [m.start() for m in _BLANK_LINE.finditer(text)] + [len(text)]


def math_spans(text: str) -> list[MathSpan]:
    """The math spans of `text` (module docstring, PAIRING and SURE). Linear:
    every closer is found by bisection in an index built once."""
    text = text or ""
    tokens = [(m.start(), m.end(), m.group()) for m in _TOKEN.finditer(text)]
    starts = [t[0] for t in tokens]
    runs: dict[int, list[tuple[int, int]]] = {}  # dollar runs by size, escaped or not
    for m in _DOLLARS.finditer(text):
        runs.setdefault(m.end() - m.start(), []).append(m.span())
    closers: dict[str, list[tuple[int, int]]] = {}
    for start, end, token in tokens:
        if token in ("\\)", "\\]"):
            closers.setdefault(token, []).append((start, end))
    ends = _paragraph_ends(text)
    spans: list[MathSpan] = []
    k = 0
    while k < len(tokens):
        start, end, token = tokens[k]
        if token[0] == "$":
            candidates = runs.get(len(token), [])
        elif token in _TEX_CLOSERS:
            candidates = closers.get(_TEX_CLOSERS[token], [])
        else:
            k += 1  # an escaped character
            continue
        paragraph_end = ends[bisect_right(ends, start)]  # a token never starts a blank line
        n = bisect_left(candidates, (end,))
        if n < len(candidates) and candidates[n][0] < paragraph_end:
            close = candidates[n]
            spans.append(MathSpan(end, close[0], True, False, (start, end), close))
            k = bisect_left(starts, close[1])
        elif paragraph_end == len(text):
            spans.append(MathSpan(end, len(text), False, False, (start, end), None))
            break
        else:
            k += 1  # the paragraph ended first: a literal opener
    return _with_doubts(text, spans, ends)


def _with_doubts(text: str, spans: list[MathSpan], ends: list[int]) -> list[MathSpan]:
    """`spans`, each marked `sure` when nothing about it is in doubt."""
    if not spans or _TEXT_DOUBT.search(text):
        return spans
    masked = list(text)  # a "|" or a "<" inside math is math, not a table or a tag
    for span in spans:
        masked[span.start : span.end] = " " * (span.end - span.start)
    doubts = _Doubts(text, "".join(masked), ends)
    for span in spans:  # a span over lines: the frontend may end its paragraph sooner
        if "\n" in text[span.start : span.end]:
            doubts.paragraphs[bisect_right(ends, span.opener[0])] = True
    return [span._replace(sure=_sure(text, span, doubts)) for span in spans]


class _Doubts:
    """The paragraph doubts of module docstring SURE, each paragraph read once."""

    def __init__(self, text: str, masked: str, ends: list[int]) -> None:
        self.text, self.masked, self.ends = text, masked, ends
        self.paragraphs: dict[int, bool] = {}

    def paragraph(self, at: int) -> bool:
        p = bisect_right(self.ends, at)
        if p not in self.paragraphs:
            start = self.ends[p - 1] if p else 0
            end = self.ends[p] if p < len(self.ends) else len(self.text)
            part = self.text[start:end]
            self.paragraphs[p] = bool(
                _TEX_OPENER.search(part)
                or ("\\$" in part and "$$" in part)
                or _LINE_DOUBT.search(part)
                or _PARAGRAPH_DOUBT.search(self.masked, start, end)
            )
        return self.paragraphs[p]


def _sure(text: str, span: MathSpan, doubts: _Doubts) -> bool:
    if not span.closed or text[span.opener[0]] != "$" or span.opener[1] - span.opener[0] > 2:
        return False
    content = text[span.start : span.end]
    if "\n" in content or "\\$" in content or not content.strip():
        return False
    if doubts.paragraph(span.opener[0]):
        return False
    return typesets(content, display=span.opener[1] - span.opener[0] == 2)


# ── TYPESETS ─────────────────────────────────────────────────────────────────


class _Doubt(Exception):
    """The grammar cannot vouch for the span."""


def typesets(content: str, display: bool = False) -> bool:
    """KaTeX certainly parses `content` (module docstring, TYPESETS)."""
    try:
        end = _Grammar(content, display).body(0, "", 0)
    except (_Doubt, RecursionError):
        return False
    return end == len(content)


_WORD = re.compile(r"[A-Za-z]+")
#: control symbols that are one character, and so may be an argument
_CHARACTER_SYMBOLS = frozenset("{}|%$#&_")
_NOT_ARGUMENTS = frozenset(
    {"left", "right", "middle", "begin", "over", "\\\\", "dx", "dy", "dt", "Var", "Cov", "Tr",
     "rank", "diag", "R", "Z", "N", "Q", "C", "F", "E", "Pr", "eps"}
)
_SPACE = re.compile(r"\s*")


class _Group:
    """What one group of the grammar tracks."""

    __slots__ = ("environment", "lefts", "overs", "scripts", "top")

    def __init__(self, environment: bool, top: bool) -> None:
        self.environment = environment  # "&" and "\\\\" are allowed here
        self.top = top  # the span itself: "\\\\" (a line break) is allowed here too
        self.lefts = 0  # "\\left"s not yet closed
        self.overs = 0  # "\\over"s (one per group)
        self.scripts: set[str] = set()  # the scripts the current atom has


class _Grammar:
    def __init__(self, src: str, display: bool) -> None:
        self.src = src
        self.display = display

    def body(self, i: int, stop: str, depth: int, environment: bool = False) -> int:
        """Math from `i` to the `stop` character ("" = the end); the position of the stop."""
        if depth > _MAX_NESTING:
            raise _Doubt
        src = self.src
        group = _Group(environment, top=not stop and not environment)
        while i < len(src) and src[i] != stop:
            c = src[i]
            if c.isspace():
                i += 1
                continue
            reader = _READERS.get(c)
            if reader is None:
                group.scripts = set()  # a new atom
                i += 1
                continue
            i = reader(self, i, stop, depth, group)
        if group.lefts or (stop and (i >= len(src) or src[i] != stop)):
            raise _Doubt
        return i

    def _close(self, i: int, stop: str, depth: int, group: _Group) -> int:
        if self.src[i] == "]":  # a bracket outside an optional argument is a character
            group.scripts = set()
            return i + 1
        raise _Doubt  # a "}" that closes nothing

    def _script(self, i: int, stop: str, depth: int, group: _Group) -> int:
        c = self.src[i]
        if c in group.scripts:
            raise _Doubt  # a double superscript or subscript
        group.scripts.add(c)
        return self.script(i + 1, depth)

    def _prime(self, i: int, stop: str, depth: int, group: _Group) -> int:
        if "^" in group.scripts:
            raise _Doubt
        group.scripts.add("^")
        return i + 1

    def _comment(self, i: int, stop: str, depth: int, group: _Group) -> int:
        if stop:  # a comment inside a group hides its "}"
            raise _Doubt
        return len(self.src)

    def _never(self, i: int, stop: str, depth: int, group: _Group) -> int:
        raise _Doubt

    def _cell(self, i: int, stop: str, depth: int, group: _Group) -> int:
        if not group.environment:
            raise _Doubt
        group.scripts = set()
        return i + 1

    def _open(self, i: int, stop: str, depth: int, group: _Group) -> int:
        group.scripts = set()
        return self.body(i + 1, "}", depth + 1) + 1

    def _command(self, i: int, stop: str, depth: int, group: _Group) -> int:
        group.scripts = set()
        name, i = self.control(i)
        if name is None:
            return i
        if name == "\\\\":
            if not (group.environment or group.top):
                raise _Doubt
            return self.row_option(i)
        if name in ("left", "right", "middle"):
            group.lefts += {"left": 1, "right": -1, "middle": 0}[name]
            if group.lefts < 0 or (name == "middle" and group.lefts == 0):
                raise _Doubt
            return self.delimiter(i)
        if name == "over":
            group.overs += 1
            j = _SPACE.match(self.src, i).end()
            if group.overs > 1 or self.src[j : j + 1] in ("^", "_", "'"):
                raise _Doubt  # a script on "\\over" itself does not parse
            return i
        if name == "begin":
            return self.environment(i, depth)
        return self.arguments(name, i, depth)

    def control(self, i: int) -> tuple[str | None, int]:
        """The control sequence at `i`: (its name — None for a control
        symbol that is a character or a space —, where it ends)."""
        src = self.src
        if i + 1 >= len(src):
            raise _Doubt
        m = _WORD.match(src, i + 1)
        if m:
            name = m.group()
            if name not in SIGNATURES:
                raise _Doubt
            return name, m.end()
        ch = src[i + 1]
        if ch == "\\":
            return "\\\\", i + 2
        if ch in ",;:!> {}|%$#&_":
            return None, i + 2
        raise _Doubt

    def arguments(self, name: str, i: int, depth: int) -> int:
        for kind in SIGNATURES[name]:
            i = _SPACE.match(self.src, i).end()
            if kind == "a":
                i = self.argument(i, depth)
            elif kind == "o":
                i = self.optional(i, depth)
            elif kind == "t":
                i = self.text_argument(i)
            elif kind == "c":
                i = self.braced(i, COLOUR)
            elif kind == "l":
                i = self.braced(i, LENGTH)
            elif kind == "L":
                m = LENGTH.match(self.src, i)
                if not m or not m.group().strip():
                    raise _Doubt
                i = m.end()
            elif kind == "d":
                i = self.delimiter(i)
            elif kind == "n":  # a following token must exist ("\not=")
                if i >= len(self.src) or self.src[i] in "}&^_":
                    raise _Doubt
        return i

    def argument(self, i: int, depth: int) -> int:
        """One argument: a braced group, one character, or a control word
        that takes none."""
        src = self.src
        if i >= len(src) or src[i] in "}]^_&#%$'":
            raise _Doubt
        if src[i] == "{":
            return self.body(i + 1, "}", depth + 1) + 1
        if src[i] == "\\":
            name, end = self.control(i)
            if name is None and src[i + 1] not in _CHARACTER_SYMBOLS:
                raise _Doubt  # a space or a spacing command is no argument
            if name is not None and name not in ARGUMENT_WORDS:
                raise _Doubt
            return end
        return i + 1

    def script(self, i: int, depth: int) -> int:
        i = _SPACE.match(self.src, i).end()
        return self.argument(i, depth)

    def optional(self, i: int, depth: int) -> int:
        if i < len(self.src) and self.src[i] == "[":
            return self.body(i + 1, "]", depth + 1) + 1
        return i

    def braced(self, i: int, pattern: re.Pattern[str]) -> int:
        src = self.src
        close = src.find("}", i)
        if i >= len(src) or src[i] != "{" or close == -1 or not pattern.fullmatch(src[i + 1 : close]):
            raise _Doubt
        return close + 1

    def text_argument(self, i: int) -> int:
        """A braced argument set as text: letters, digits, spaces, punctuation,
        text escapes and the text commands of TEXT_WORDS."""
        src = self.src
        if i >= len(src) or src[i] != "{":
            raise _Doubt
        depth, i = 1, i + 1
        while i < len(src):
            c = src[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
            elif c in "^_&#%$~":
                raise _Doubt
            elif c == "\\":
                m = _WORD.match(src, i + 1)
                if m:
                    if m.group() not in TEXT_WORDS:
                        raise _Doubt
                    i = m.end()
                    continue
                if i + 1 >= len(src) or src[i + 1] not in TEXT_SYMBOLS:
                    raise _Doubt
                i += 2
                continue
            i += 1
        raise _Doubt

    def delimiter(self, i: int) -> int:
        src = self.src
        i = _SPACE.match(src, i).end()
        if i < len(src) and src[i] in DELIMITER_SYMBOLS:
            return i + 1
        if src.startswith(("\\{", "\\}", "\\|"), i):
            return i + 2
        m = _WORD.match(src, i + 1) if i < len(src) and src[i] == "\\" else None
        if m and m.group() in DELIMITER_WORDS:
            return m.end()
        raise _Doubt

    def row_option(self, i: int) -> int:
        """After "\\\\": an optional "[length]"."""
        if i < len(self.src) and self.src[i] == "[":
            close = self.src.find("]", i)
            if close == -1 or not LENGTH.fullmatch(self.src[i + 1 : close]):
                raise _Doubt
            return close + 1
        return i

    def environment(self, i: int, depth: int) -> int:
        """After "\\begin": the name, its column spec, the body and its "\\end"."""
        src = self.src
        m = re.compile(r"\{([A-Za-z]+\*?)\}").match(src, i)
        if not m or m.group(1) not in ENVIRONMENTS:
            raise _Doubt
        name, i = m.group(1), m.end()
        if ENVIRONMENTS[name] == "columns":
            spec = re.compile(r"\{[lcr| ]+\}").match(src, i)
            if not spec:
                raise _Doubt
            i = spec.end()
        end = src.find("\\end{" + name + "}", i)
        if end == -1 or "%" in src[i:end]:  # a comment could hide the real "\\end"
            raise _Doubt
        inner = _Grammar(src[i:end], self.display)
        if inner.body(0, "", depth + 1, environment=True) != end - i:
            raise _Doubt
        return end + len("\\end{" + name + "}")


_READERS = {
    "}": _Grammar._close,
    "]": _Grammar._close,
    "^": _Grammar._script,
    "_": _Grammar._script,
    "'": _Grammar._prime,
    "%": _Grammar._comment,
    "#": _Grammar._never,
    "$": _Grammar._never,
    "&": _Grammar._cell,
    "{": _Grammar._open,
    "\\": _Grammar._command,
}
