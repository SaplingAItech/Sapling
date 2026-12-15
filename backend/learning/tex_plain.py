"""LaTeX read as the plain math a student sees rendered (spec §13 A173). Pure.

The answer-leak detector (learning/leak.py) and the A34 answer tokens
(learning/checks.py) read PLAIN TEXT: "6x^2", "1/2", "2πr". A tutor that
writes rendered math (KaTeX, `$…$`) spells the same answers "$6 \\cdot x^{2}$",
"\\frac{1}{2}", "2\\pi r", and a token rule that reads the source misses them
(#920). `detex` rewrites LaTeX source toward what the student SEES, in the
plain spellings the A34 tokenizer already understands; the detector then
judges both the source and this rewrite.

    detex(text) -> Detexed(text, spans)   the rewrite and, per character of
                                           it, its (start, end) in the source
    plain(text) -> str                     detex(text or "").text
    has_tex(text) -> bool                  False guarantees detex is identity

Stdlib only, no I/O, one pass. It never raises on any str: an unbalanced
brace, a lone backslash, a half-streamed macro ("\\fra"), control characters
and nesting of any depth are all read as far as the rules below reach.

THE RULES (one lexeme at a time, left to right):

- math delimiters are dropped: "$", "$$", "\\(", "\\)", "\\[", "\\]". "\\$" is
  a literal dollar. A "$" is dropped wherever it stands (a price "$5" reads
  "5"): the rewrite never tracks math mode.
- a control word ("\\" and ASCII letters) swallows the spaces and tabs after
  it, and at most one line break (TeX does): "2\\pi r" is "2πr".
- "\\frac{a}{b}" (and "\\dfrac", "\\tfrac", "\\cfrac") is "a/b". A group that
  is one simple run (letters and digits, a decimal part allowed: "2", "x",
  "2x", "0.5") is written bare, anything else in parentheses:
  "\\frac{x+1}{2}" is "(x+1)/2". An argument without braces is one lexeme
  ("\\frac12" is "1/2"). "\\binom{n}{k}" is "(n choose k)". The infix
  "{a \\over b}" is "a /b".
- "^{…}" and "_{…}": bare when simple ("x^{2}" is "x^2"), else "^(…)". An
  empty group is dropped. "^\\circ" / "^{\\circ}" is the degree sign "°" and
  "^\\prime" / "^{\\prime}" a prime "'" (no "^": a plain text writes neither).
- "\\sqrt{x}" is "√x" / "√(…)"; "\\sqrt[3]{x}" is "∛x", "[4]" is "∜x", any
  other index n is "(n)√x".
- operators become the symbol the A34 tokenizer reads: "\\cdot", "\\times",
  "\\ast" → "*" (the tokenizer folds "*" to juxtaposition); "\\div" → "÷";
  "\\pm", "\\le"/"\\leq", "\\ge"/"\\geq", "\\ne"/"\\neq", "\\approx",
  "\\to"/"\\rightarrow", "\\Rightarrow"/"\\implies", "\\infty", "\\sum",
  "\\prod", "\\int", "\\partial" and the other names in `_SYMBOLS` → their
  Unicode symbol; "\\not=" → "≠" (any other "\\not" is dropped).
- Greek letters become their Unicode letters ("\\pi" → "π"); the variant
  forms read as the plain letter ("\\varepsilon" and "\\epsilon" are "ε").
- escaped characters are the character: "\\%", "\\{", "\\}", "\\_", "\\&",
  "\\#", "\\$" — and so is any other backslash-symbol pair this list does not
  name ("\\|" is "|"). A backslash at the very end stays a backslash.
- spacing: "\\,", "\\;", "\\:", "\\ ", "\\quad", "\\qquad" (and the other names
  in `_SPACES_WORDS`) are one space; "\\!" is nothing; "\\\\" (a line break)
  is one space.
- sizing and style with no visible text are dropped: "\\left", "\\right",
  "\\middle" (and the "." of "\\left." / "\\right.", the null delimiter), the
  "\\big" family, "\\displaystyle", "\\textstyle", "\\limits", "\\nolimits", …
  (`_DROPPED`).
- wrappers are reduced to their contents: "\\text", "\\textbf", "\\textit",
  "\\texttt", "\\mathrm", "\\mathbf", "\\mathit", "\\mathsf", "\\mathtt",
  "\\mathbb", "\\mathcal", "\\operatorname", "\\boxed", "\\underline",
  "\\overline", "\\hat", "\\bar", "\\vec", "\\tilde", … (`_WRAPPERS`): the
  word is dropped, its braces are dropped as any bare brace is.
- "\\begin{…}" and "\\end{…}" are dropped with their name (and the column
  spec of an array); between them "&" is a space. Elsewhere "&" is itself.
- an argument that shows no text is dropped with its macro: "\\phantom{…}",
  "\\label{…}", "\\color{…}", the colour of "\\textcolor{…}{…}", "\\hspace{…}"
  (`_HIDDEN_ARG`) — only when its braces balance; an unclosed one stays.
- an UNKNOWN control word keeps its name as a word, set off by spaces
  ("\\sin x" is " sin x", "\\foo" is " foo "): the rewrite fails toward
  matching and never silently deletes a name it does not know.
- every remaining bare brace is dropped.
- JSON-eaten escapes (defence in depth: the model writes LaTeX inside a JSON
  string, and "\\frac" written with one backslash arrives as FORM FEED +
  "rac"): U+000C or U+0008 followed by letters is read as "\\f…" / "\\b…";
  TAB, CR or LF followed by letters that complete a control word THIS MODULE
  KNOWS ("\\times", "\\rho", "\\right", "\\neq", "\\nu", "\\to", …) is read as
  that control word — one that takes a braced argument ("\\text{", "\\tfrac{")
  only when the brace follows. Function names are not in that list: TAB +
  "an" stays a tab and the word "an", never "\\tan".

`marks=True` (the detector's own reading; `plain` never sets it) keeps one
piece of emphasis the option rule reads: a text-emphasis wrapper around ONE
letter is written as that letter in emphasis — "\\boxed{C}" / "\\fbox{C}" is
"[C]", "\\textbf{C}" / "\\emph{C}" / "\\textit{C}" / "\\underline{C}" is "_C_"
— as Markdown "**C**" is to the same rule. The math fonts ("\\mathbf{A}", a
matrix) are not emphasis and stay bare.

SPANS. Every lexeme is one unit: each character it becomes carries the whole
source span of that lexeme (learning.checks._normalised's convention), so a
cut never lands inside one. An unchanged character spans itself; "π" spans
"\\pi " with the space it swallowed; everything a "\\frac{…}{…}", a "\\sqrt{…}"
or a "^{…}" becomes spans that whole construct, nested ones included. Spans
are monotone (starts and ends never decrease) and lie inside the source.

KNOWN LIMITS (each is a miss or an over-read of THIS view only; the detector
also reads the source, so none loses what the source reading finds):

- no math mode: "\\pi is" outside "$…$" glues to "πis" as it would inside.
- letters keep the spacing the source gives them: "2\\pi r" is "2πr" and
  "2\\pi\\,r" is "2π r". The A34 tokenizer reads a letter run as one word, so
  each matches only the plain answer spelled the same way.
- a newline before a lone "u", "e", "eq", "ot", … is read as "\\nu", "\\ne",
  "\\neq", "\\not" (the JSON rule cannot tell an eaten escape from a line that
  starts with that word).
- "\\frac{1}{2x}" is "1/2x": brackets are no A34 token, so precedence is not
  the rewrite's to state.
- nesting deeper than _MAX_DEPTH constructs is kept as written (source text),
  not rewritten — a bound on the stack, never reached by real math.
- "%" is a literal percent sign, never a TeX comment; "~" is itself.
- "\\not\\in", "\\not\\equiv" drop the "\\not" (only "\\not=" is negated).
- environments are read as their cells in order; a matrix is not laid out.
- definitions are not expanded: the body of a "\\def" / "\\newcommand" is
  read where it is written, and a use of the new macro reads as its name.
  Nor is a character written by its code ("\\char").
- a thin space inside a number stays a space: "1\\,250" is "1 250", two
  numbers to the A34 tokenizer, as the plain "1 250" is.
"""

from __future__ import annotations

import re
from typing import NamedTuple


class Detexed(NamedTuple):
    text: str  # the plain-math rewrite of the source
    spans: list[tuple[int, int]]  # per character of `text`, its (start, end) in the SOURCE


# How many constructs with arguments (\frac, \sqrt, ^{…}, …) may nest before
# the inner source is kept as written: a bound on the recursion, not a rule of
# the rewrite (real math nests three or four deep).
_MAX_DEPTH = 16
# The longest braced argument `marks` reads as one emphasised letter's group.
_MARK_GROUP_MAX_CHARS = 48

_GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "θ", "iota": "ι", "kappa": "κ",
    "varkappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "omicron": "ο", "pi": "π",
    "varpi": "π", "rho": "ρ", "varrho": "ρ", "sigma": "σ", "varsigma": "ς", "tau": "τ",
    "upsilon": "υ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π",
    "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}  # fmt: skip
_SYMBOLS = {
    "cdot": "*", "times": "*", "ast": "*", "div": "÷", "over": "/", "pm": "±", "mp": "∓",
    "le": "≤", "leq": "≤", "leqslant": "≤", "ge": "≥", "geq": "≥", "geqslant": "≥",
    "ne": "≠", "neq": "≠", "approx": "≈", "lt": "<", "gt": ">",
    "to": "→", "rightarrow": "→", "longrightarrow": "→", "leftarrow": "←", "gets": "←",
    "Rightarrow": "⇒", "implies": "⇒", "Longrightarrow": "⇒",
    "Leftrightarrow": "⇔", "iff": "⇔", "leftrightarrow": "↔", "mapsto": "↦",
    "infty": "∞", "sum": "∑", "prod": "∏", "int": "∫", "partial": "∂", "nabla": "∇",
    "equiv": "≡", "sim": "∼", "propto": "∝", "in": "∈", "notin": "∉",
    "subset": "⊂", "subseteq": "⊆", "supset": "⊃", "supseteq": "⊇", "cup": "∪", "cap": "∩",
    "emptyset": "∅", "varnothing": "∅", "forall": "∀", "exists": "∃",
    "neg": "¬", "lnot": "¬", "land": "∧", "wedge": "∧", "lor": "∨", "vee": "∨",
    "angle": "∠", "circ": "∘", "degree": "°", "prime": "′", "bullet": "•",
    "ell": "ℓ", "hbar": "ℏ", "perp": "⊥", "parallel": "∥", "oplus": "⊕", "otimes": "⊗",
    "triangle": "△", "therefore": "∴", "because": "∵", "colon": ":",
    "ldots": "...", "cdots": "...", "dots": "...", "vdots": "...", "ddots": "...",
    "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉",
    "vert": "|", "lvert": "|", "rvert": "|", "mid": "|", "Vert": "‖", "lVert": "‖", "rVert": "‖",
    "lbrace": "{", "rbrace": "}", "lbrack": "[", "rbrack": "]", "backslash": "\\",
}  # fmt: skip
_SPACES_WORDS = (
    "quad", "qquad", "enspace", "enskip", "thinspace", "medspace", "thickspace", "space",
    "nobreakspace", "newline", "par", "operatorname",
)  # fmt: skip
_DROPPED = (
    "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr", "Biggl",
    "Biggr", "bigm", "Bigm", "biggm", "Biggm",
    "displaystyle", "textstyle", "scriptstyle", "scriptscriptstyle", "limits", "nolimits",
    "nonumber", "notag", "hline", "centering", "noindent", "allowbreak", "nobreak", "strut",
    "mathstrut", "negthinspace", "tiny", "small", "normalsize", "large", "Large", "LARGE",
    "huge", "Huge", "rm", "bf", "it", "sf", "tt", "cal", "boldmath", "unboldmath",
)  # fmt: skip
_WRAPPERS = (
    "text", "textbf", "textit", "texttt", "textrm", "textsf", "textnormal", "textup", "emph",
    "mathrm", "mathbf", "mathit", "mathsf", "mathtt", "mathbb", "mathcal", "mathfrak", "mathscr",
    "mathnormal", "boldsymbol", "bm", "pmb", "boxed", "fbox", "mbox", "hbox",
    "underline", "overline", "hat", "widehat", "bar", "vec", "tilde", "widetilde", "dot", "ddot",
    "check", "breve", "acute", "grave", "overrightarrow", "overleftarrow", "underbrace",
    "overbrace", "cancel", "bcancel", "xcancel", "sout", "tag", "mathop", "mathrel", "mathbin",
    "mathord", "mathopen", "mathclose", "mathpunct", "mathinner", "smash", "stackrel", "overset",
    "underset", "substack",
)  # fmt: skip
#: control word → what it is rewritten to (a word in no table keeps its name)
_WORDS: dict[str, str] = {
    **_GREEK,
    **_SYMBOLS,
    **dict.fromkeys(_SPACES_WORDS, " "),
    **dict.fromkeys(_DROPPED, ""),
    **dict.fromkeys(_WRAPPERS, ""),
}
_FRACTIONS = ("frac", "dfrac", "tfrac", "cfrac")
_BINOMIALS = ("binom", "dbinom", "tbinom")
_DELIMITER_SIZES = ("left", "right", "middle")
_HIDDEN_ARG = (
    "phantom", "hphantom", "vphantom", "label", "color", "textcolor", "colorbox",
    "hspace", "vspace",
)  # fmt: skip
_COLUMN_ENVIRONMENTS = frozenset({"array", "tabular", "subarray", "alignat", "alignedat"})
# `marks`: the text-emphasis wrappers and what one letter inside them reads as
_MARKED = {
    "boxed": ("[", "]"),
    "fbox": ("[", "]"),
    "textbf": ("_", "_"),
    "emph": ("_", "_"),
    "textit": ("_", "_"),
    "underline": ("_", "_"),
}
_CONTROL_SYMBOLS = {
    ",": " ", ";": " ", ":": " ", " ": " ", "\\": " ", "!": "",
    "(": "", ")": "", "[": "", "]": "",
}  # fmt: skip
_ROOTS = {"": "√", "2": "√", "3": "∛", "4": "∜"}
# A superscript that is a mark, not a power: written without its "^".
_SCRIPT_MARKS = {"∘": "°", "°": "°", "′": "'", "′′": "''", "′′′": "'''"}
_UNBRACED_MARKS = {"circ": "°", "degree": "°", "prime": "'"}

_LETTERS = re.compile(r"[A-Za-z]+")
_AFTER_WORD = re.compile(r"[ \t]*(?:\r?\n[ \t]*)?")
_BLANKS = re.compile(r"[ \t]*")
_SIMPLE = re.compile(r"[^\W_]+(?:\.[0-9]+)?|\.[0-9]+")
_ROOT_INDEX = re.compile(r"\[\s{0,4}([^\]\[{}\\$\s]{1,8})\s{0,4}\]")
_ENVIRONMENT_NAME = re.compile(r"[ \t]*\{\s{0,4}([A-Za-z]{0,24})\*?\s{0,4}\}?")
_UNBRACED_MARK = re.compile(r"\\(circ|degree|prime)(?![A-Za-z])")
_BRACE_OR_ESCAPE = re.compile(r"\\[\s\S]|[{}]")
_ONE_LETTER = re.compile(r"[A-Za-z]")
# Every character a rule reads; a run of anything else is copied as it stands.
_SPECIAL = re.compile(r"[\\${}^_&\x08\x0c\t\r\n]")

# JSON-eaten escapes: the letter each control character was, and the tails that
# complete a control word this module knows after TAB / CR / LF.
_EATEN_LETTER = {"\x0c": "f", "\x08": "b", "\t": "t", "\r": "r", "\n": "n"}
_BRACED_WORDS = frozenset(
    {*_WRAPPERS, *_FRACTIONS, *_BINOMIALS, *_HIDDEN_ARG, "sqrt", "begin", "end", "operatorname"}
)
_KNOWN_WORDS = frozenset({*_WORDS, *_BRACED_WORDS, *_DELIMITER_SIZES, "not"})


def _eaten_tails(letter: str) -> str:
    """The regex of what may follow the control character that was `letter`
    for the two to read as a known control word."""

    def tails(names) -> str:
        found = sorted((n[1:] for n in names if n[0] == letter and len(n) > 1), key=len, reverse=True)
        return "|".join(found) if found else "(?!)"

    bare = tails(_KNOWN_WORDS - _BRACED_WORDS)
    braced = tails(_BRACED_WORDS)
    return rf"(?:(?:{bare})(?![A-Za-z])|(?:{braced})(?=[ \t]*\{{))"


_EATEN_KNOWN = {ch: re.compile(_eaten_tails(_EATEN_LETTER[ch])) for ch in "\t\r\n"}
_TEX = re.compile(
    r"[\\${}\x08\x0c]|" + "|".join(f"{re.escape(ch)}{_eaten_tails(_EATEN_LETTER[ch])}" for ch in "\t\r\n")
)


def has_tex(text: str | None) -> bool:
    """A cheap test: False guarantees `detex(text).text == text`. True says
    only that the text holds a character the rewrite reads (a backslash, "$",
    a brace, a JSON-eaten escape) — the rewrite may still change nothing."""
    return bool(text) and _TEX.search(text) is not None


def _brace_pairs(src: str) -> dict[int, int]:
    """Each group-opening "{" → its closing "}" (escaped braces are no group;
    an unclosed "{" and an unopened "}" are in no pair)."""
    pairs: dict[int, int] = {}
    stack: list[int] = []
    for m in _BRACE_OR_ESCAPE.finditer(src):
        ch = m.group()
        if ch == "{":
            stack.append(m.start())
        elif ch == "}" and stack:
            pairs[stack.pop()] = m.start()
    return pairs


def _group(text: str) -> str:
    """An argument as it is written after "/", "√", "^" or "_": bare when it
    is one simple run, else in parentheses."""
    text = text.strip()
    return text if not text or _SIMPLE.fullmatch(text) else f"({text})"


class _Scan:
    """One rewrite of one source. Every `_x(…)` lexeme reader returns (what
    the lexeme becomes, where the next one starts), the end always past `i`."""

    __slots__ = ("src", "pairs", "environments", "marks")

    def __init__(self, src: str, marks: bool):
        self.src = src
        self.pairs = _brace_pairs(src)
        self.environments = 0  # how many \begin are open: "&" is a cell break
        self.marks = marks

    def convert(self, lo: int, hi: int, depth: int, spans: list[tuple[int, int]] | None) -> str:
        """src[lo:hi] rewritten; `spans` (the top level's) gets each character's source span."""
        src = self.src
        out: list[str] = []
        i = lo
        while i < hi:
            m = _SPECIAL.search(src, i, hi)
            j = m.start() if m else hi
            if j > i:  # a run no rule reads: itself, character by character
                out.append(src[i:j])
                if spans is not None:
                    spans.extend((k, k + 1) for k in range(i, j))
                i = j
                continue
            piece, end = self.lexeme(i, hi, depth)
            if piece:
                out.append(piece)
                if spans is not None:
                    spans.extend([(i, end)] * len(piece))
            i = end
        return "".join(out)

    def lexeme(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        ch = self.src[i]
        reader = _READERS.get(ch)
        return (ch, i + 1) if reader is None else reader(self, i, hi, depth)

    # ── one-character lexemes ────────────────────────────────────────────────

    def _dropped(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        return "", i + 1

    def _cell(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        return (" " if self.environments else "&"), i + 1

    def _script(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        src = self.src
        ch = src[i]
        if ch == "^":
            m = _UNBRACED_MARK.match(src, i + 1, hi)
            if m:
                return _UNBRACED_MARKS[m.group(1)], m.end()
        if i + 1 >= hi or src[i + 1] != "{":
            return ch, i + 1
        body, end = self.arg(i + 1, hi, depth)
        body = body.strip()
        if ch == "^" and body in _SCRIPT_MARKS:
            return _SCRIPT_MARKS[body], end
        return (ch + _group(body) if body else ""), end

    # ── control sequences ────────────────────────────────────────────────────

    def _control(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        src = self.src
        m = _LETTERS.match(src, i + 1, hi)
        if m:
            return self.word(m.group(), m.end(), hi, depth)
        if i + 1 >= hi:
            return "\\", i + 1  # a lone backslash at the end stays
        ch = src[i + 1]
        return _CONTROL_SYMBOLS.get(ch, ch), i + 2

    def _eaten(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        """A control character that may be a JSON-eaten escape (module docstring)."""
        src = self.src
        ch = src[i]
        known = _EATEN_KNOWN.get(ch)
        m = (_LETTERS if known is None else known).match(src, i + 1, hi)
        if not m:
            return ch, i + 1
        return self.word(_EATEN_LETTER[ch] + m.group(), m.end(), hi, depth)

    def word(self, name: str, end: int, hi: int, depth: int) -> tuple[str, int]:
        """The control word `name`, its letters ending at `end`."""
        end = _AFTER_WORD.match(self.src, end, hi).end()
        reader = _WORD_READERS.get(name)
        if reader is not None:
            return reader(self, name, end, hi, depth)
        piece = _WORDS.get(name)
        return (f" {name} " if piece is None else piece), end

    def arg(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        """The argument at `i`, rewritten: a braced group (an unclosed one
        reaches `hi`), else one lexeme; "" when nothing is there to take."""
        src = self.src
        i = _BLANKS.match(src, i, hi).end()
        if i >= hi or src[i] in "}$":
            return "", i
        deep = depth >= _MAX_DEPTH
        if src[i] != "{":
            return (src[i], i + 1) if deep else self.lexeme(i, hi, depth + 1)
        close = min(self.pairs.get(i, hi), hi)
        inner = src[i + 1 : close] if deep else self.convert(i + 1, close, depth + 1, None)
        return inner, min(close + 1, hi)

    def _skip_group(self, i: int, hi: int) -> int:
        """Past the balanced braced group at `i` (blanks before it allowed); `i` when none."""
        start = _BLANKS.match(self.src, i, hi).end()
        close = self.pairs.get(start) if start < hi and self.src[start] == "{" else None
        return i if close is None or close >= hi else close + 1

    def _fraction(self, name: str, end: int, hi: int, depth: int) -> tuple[str, int]:
        top, end = self.arg(end, hi, depth)
        bottom, end = self.arg(end, hi, depth)
        return f"{_group(top)}/{_group(bottom)}", end

    def _binomial(self, name: str, end: int, hi: int, depth: int) -> tuple[str, int]:
        top, end = self.arg(end, hi, depth)
        bottom, end = self.arg(end, hi, depth)
        return f"({top.strip()} choose {bottom.strip()})", end

    def _root(self, name: str, end: int, hi: int, depth: int) -> tuple[str, int]:
        index = ""
        m = _ROOT_INDEX.match(self.src, end, hi)
        if m:
            index, end = m.group(1), m.end()
        body, end = self.arg(end, hi, depth)
        return _ROOTS.get(index, f"({index})√") + _group(body), end

    def _environment(self, name: str, end: int, hi: int, depth: int) -> tuple[str, int]:
        m = _ENVIRONMENT_NAME.match(self.src, end, hi)
        environment = ""
        if m:
            environment, end = m.group(1), m.end()
        if name == "begin":
            self.environments += 1
            if environment in _COLUMN_ENVIRONMENTS:
                end = self._skip_group(end, hi)
        else:
            self.environments = max(0, self.environments - 1)
        return " ", end

    def _hidden(self, name: str, end: int, hi: int, depth: int) -> tuple[str, int]:
        return " ", self._skip_group(end, hi)

    def _delimiter_size(self, name: str, end: int, hi: int, depth: int) -> tuple[str, int]:
        if end < hi and self.src[end] == ".":  # "\left." / "\right.": the null delimiter
            end += 1
        return "", end

    def _negation(self, name: str, end: int, hi: int, depth: int) -> tuple[str, int]:
        if end < hi and self.src[end] == "=":
            return "≠", end + 1
        return "", end

    def _emphasis(self, name: str, end: int, hi: int, depth: int) -> tuple[str, int]:
        """`marks`: a text-emphasis wrapper around one letter keeps its
        emphasis; any other use is the bare wrapper (dropped, contents kept)."""
        src = self.src
        close = self.pairs.get(end) if self.marks and end < hi and src[end] == "{" else None
        if close is None or close >= hi or close - end > _MARK_GROUP_MAX_CHARS:
            return "", end
        inner, after = self.arg(end, hi, depth)
        letter = inner.strip()
        if not _ONE_LETTER.fullmatch(letter):
            return inner, after
        opening, closing = _MARKED[name]
        return f"{opening}{letter}{closing}", after


_READERS = {
    "\\": _Scan._control,
    "$": _Scan._dropped,
    "{": _Scan._dropped,
    "}": _Scan._dropped,
    "^": _Scan._script,
    "_": _Scan._script,
    "&": _Scan._cell,
    **dict.fromkeys(_EATEN_LETTER, _Scan._eaten),
}
_WORD_READERS = {
    **dict.fromkeys(_FRACTIONS, _Scan._fraction),
    **dict.fromkeys(_BINOMIALS, _Scan._binomial),
    "sqrt": _Scan._root,
    "begin": _Scan._environment,
    "end": _Scan._environment,
    **dict.fromkeys(_HIDDEN_ARG, _Scan._hidden),
    **dict.fromkeys(_DELIMITER_SIZES, _Scan._delimiter_size),
    "not": _Scan._negation,
    **dict.fromkeys(_MARKED, _Scan._emphasis),
}


def detex(text: str, *, marks: bool = False) -> Detexed:
    """`text` read as the plain math it renders as (module docstring), with
    the source span of every character. Identity when `has_tex(text)` is
    False. Never raises on a str. `marks`: keep one emphasised letter's
    emphasis (the leak detector's option rule; module docstring)."""
    if not has_tex(text):
        return Detexed(text or "", [(i, i + 1) for i in range(len(text or ""))])
    spans: list[tuple[int, int]] = []
    return Detexed(_Scan(text, marks).convert(0, len(text), 0, spans), spans)


def plain(text: str | None) -> str:
    """`detex(text or "").text`."""
    return detex(text or "").text
