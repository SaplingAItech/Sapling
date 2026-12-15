"""LaTeX read as the plain math a student sees rendered (spec §13 A173). Pure.

The answer-leak detector (learning/leak.py) and the A34 answer tokens
(learning/checks.py) read PLAIN TEXT: "6x^2", "1/2", "2πr". A tutor that
writes rendered math (KaTeX, `$…$`) spells the same answers "$6 \\cdot x^{2}$",
"\\frac{1}{2}", "2\\pi r", and a token rule that reads the source misses them
(#920). `detex` rewrites LaTeX source toward what the student SEES, in the
plain spellings the A34 tokenizer already understands; the detector then
judges the source and this rewrite.

    detex(text) -> Detexed(text, spans, markup)
                                 the rewrite; per character of it, its
                                 (start, end) in the source; and the source
                                 ranges that are markup only
    plain(text) -> str           detex(text or "").text
    has_tex(text) -> bool        False guarantees detex(text) is identity
    has_math(text) -> bool       the text opens a math span
    folds(text) -> bool          `fold=True` would change the text as it stands
    read_as_math(text) -> str    a plain text as `math=True` reads it in a span

Stdlib only, no I/O, one pass. It never raises on any str: an unbalanced
brace, a lone backslash, a half-streamed macro ("\\fra"), control characters
and nesting of any depth are all read as far as the rules below reach.

THE RULES (one lexeme at a time, left to right; they apply wherever the TeX
stands, inside a math span or not, unless a rule names the span):

- math delimiters are dropped: "$", "$$", "\\(", "\\)", "\\[", "\\]". "\\$" is
  a literal dollar.
- MATH SPANS are paired the way remark-math pairs them: a run of dollars
  opens a span that the next run of the SAME length closes ("\\(" … "\\)" and
  "\\[" … "\\]" likewise). A span that never closes is OPEN math to the end of
  the text (a streamed text is cut anywhere). A price "$5 and $6" is a span,
  as it is on screen.
- a control word ("\\" and ASCII letters) swallows the spaces and tabs after
  it, and at most one line break (TeX does): "2\\pi r" is "2πr".
- "\\frac{a}{b}" (and "\\dfrac", "\\tfrac", "\\cfrac") is "a/b". A group that
  is one simple run (letters and digits, a decimal part allowed: "2", "x",
  "2x", "0.5") is written bare, anything else in parentheses:
  "\\frac{x+1}{2}" is "(x+1)/2". An argument without braces is one lexeme
  ("\\frac12" is "1/2"). "\\binom{n}{k}" is "(n choose k)". The infix
  "{a \\over b}" is "a /b". A fraction, a root or a braced script next to a
  digit is set off by a space: the mixed number "2\\tfrac{1}{2}" is "2 1/2",
  never "21/2".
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
- "\\pmod{n}" is "(mod n)", "\\bmod" and "\\mod" are "mod", "\\pod{n}" is
  "(n)"; "\\limsup" / "\\liminf" are "lim sup" / "lim inf".
- Greek letters become their Unicode letters ("\\pi" → "π"); the variant
  forms read as the plain letter ("\\varepsilon" and "\\epsilon" are "ε").
- escaped characters are the character: "\\%", "\\{", "\\}", "\\_", "\\&",
  "\\#", "\\$" — and so is any other backslash-symbol pair this list does not
  name ("\\|" is "|"). A backslash at the very end stays a backslash.
- spacing: "\\,", "\\;", "\\:", "\\>", "\\ ", "\\quad", "\\qquad" (and the
  names in `_WIDE_SPACES` / `_THIN_SPACES`) are one space; "\\!" is nothing;
  "\\\\" (a line break, with its "*" and its "[2pt]") is one space; "\\kern",
  "\\mkern", "\\hskip", "\\mskip" and the length after them are one space.
- sizing and style with no visible text are dropped: "\\left", "\\right",
  "\\middle" (and the "." of "\\left." / "\\right.", the null delimiter), the
  "\\big" family, "\\displaystyle", "\\textstyle", "\\limits", "\\nolimits", …
  (`_DROPPED`).
- wrappers are reduced to their contents: "\\text", "\\textbf", "\\textit",
  "\\texttt", "\\mathrm", "\\mathbf", "\\mathit", "\\mathsf", "\\mathtt",
  "\\mathbb", "\\mathcal", "\\operatorname", "\\boxed", "\\underline",
  "\\overline", "\\hat", "\\bar", "\\vec", "\\tilde", … (`_WRAPPERS`): the
  word is dropped, its braces are dropped as any bare brace is. "\\tag{8}"
  shows "(8)".
- "\\begin{…}" and "\\end{…}" are dropped with their name (and the column
  spec of an array); between them "&" is a space. Elsewhere "&" is itself.
- an argument that shows no text is dropped with its macro: "\\phantom{…}",
  "\\label{…}", "\\color{…}", "\\hspace{…}" (`_HIDDEN_ARG`), the colour of
  "\\textcolor{…}{…}" and "\\colorbox{…}{…}", both colours of "\\fcolorbox"
  (`_COLOURED`) — only when its braces balance; an unclosed one stays.
- in a CLOSED math span an unescaped "%" starts a comment: it and the rest of
  its line (or of the span) are not shown ("$6% note\\nx^2$" renders 6x²).
  Anywhere else "%" is a percent sign.
- the frontend's own KaTeX macros (`KATEX_MACROS`, the twin of
  frontend/src/components/chat/MarkdownChat.tsx; a test pins the two
  together) are read as their expansion renders: "\\R" is "R" (ℝ), "\\eps"
  is "ε", "\\norm{x}" is "‖x‖", "\\dx" is " dx", "\\Var" is " Var".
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
  "an" stays a tab and the word "an", never "\\tan". TAB, CR and LF are no
  TeX signal of their own (`has_tex`): they are read this way only in a text
  that holds another one (a backslash, "$", a brace, U+000C, U+0008), so
  plain multi-line prose is never rewritten.

THREE OPTIONS, all off in `plain` (the leak detector sets them):

- `marks=True` keeps the emphasis the option rule reads around ONE CAPITAL
  letter: "\\boxed{C}", "\\fbox{C}" and a highlight ("\\colorbox{yellow}{C}",
  "\\fcolorbox{…}{…}{C}", "\\textcolor{red}{C}") read "[C]"; bold and text
  emphasis ("\\textbf{C}", "\\mathbf{C}", "\\boldsymbol{C}", "\\bm{C}",
  "\\emph{C}", "\\textit{C}", "\\underline{C}", the old "{\\bf C}") read "_C_"
  — braced or not ("\\textbf C") — as Markdown "**C**" is to the same rule.
- `math=True` reads a math span as MATH (KaTeX sets "$P V = n R T$" exactly
  as "$PV = nRT$"): inside a span, outside the text wrappers (`_TEXTUAL`:
  "\\text{…}", "\\operatorname{…}", …) and outside the macro names kept as
  words ("\\sin"), source whitespace and the thin spaces ("\\,", "\\:",
  "\\;", "\\>", "\\!", "\\kern…") vanish and every letter stands apart (it is
  followed by one space): "$PV=nRT$" and "$P V = n R T$" are both
  "P V =n R T ", and "$10\\,000$" is "10000". "\\ ", "\\quad" and the other
  wide spaces stay a space. Outside math spans nothing changes.
- `fold=True` writes the ASCII spellings of math as the symbols, on the
  rewritten text: a whole-word Greek name is its letter ("pi" → "π",
  "2pi" → "2π", "Delta" → "Δ"), ">=" "<=" "!=" "->" "=>" are "≥" "≤" "≠"
  "→" "⇒", "infinity" / "inf" is "∞", "sqrt" is "√". Operator words ("sum",
  "int", "prod", "lim") are NOT symbols: a key "sum" must not match every
  "\\sum". The fold reads plain text too (`folds`), which `has_tex` does not
  say.

SPANS. Every lexeme is one unit: each character it becomes carries the whole
source span of that lexeme (learning.checks._normalised's convention), so a
cut never lands inside one. An unchanged character spans itself; "π" spans
"\\pi " with the space it swallowed; everything a "\\frac{…}{…}", a "\\sqrt{…}"
or a "^{…}" becomes spans that whole construct, nested ones included. Spans
are monotone (starts and ends never decrease) and lie inside the source.

MARKUP. `Detexed.markup` lists the source ranges of a MATH SPAN that are
markup only — what the source spells and the rendering does not show:
exactly (1) the delimiters that open and close the span, (2) its braces,
(3) the name and backslash of a control word this module knows and renders as
something other than that word ("\\frac", "\\times", "\\right", "\\text",
"\\pi", "\\eps"; the "." of "\\left."), (4) an argument that shows no text
(a "\\phantom{…}", a colour, a "\\kern" length, an environment's name, the
"[2pt]" of a line break) and a comment. Never an unknown control word (its
name stays readable: the rewrite fails toward matching), nor a macro that
renders as its own name ("\\Var", "\\R"), nor anything that shows ("\\{",
the "8" of "\\tag{8}"). Control symbols that render a space or nothing
("\\,", "\\!", "\\\\") are not listed: they hold no letter or digit, so
no token can lie in them. Outside math spans nothing is markup: TeX that is
not in a span is not rendered, so the student reads its source. A comment is
one only in a closed span (the rule above); the rest is markup in the open
span at the end of a streamed text too. The leak detector dismisses a hit of
its source view whose token lies in markup (learning/leak.py).

KNOWN LIMITS (each is a miss or an over-read of the rewrite; the detector
also reads the source):

- without `math=True` letters keep the spacing the source gives them:
  "2\\pi r" is "2πr" and "2\\pi\\,r" is "2π r".
- `math=True` joins digits across a source space or a thin space, as the
  screen does ("$1 2$" is "12"), also after an unbraced script ("$x^2 3$" is
  "x^23", the plain convention for "x^2").
- "\\frac{1}{2x}" is "1/2x": brackets are no A34 token, so precedence is not
  the rewrite's to state.
- nesting deeper than _MAX_DEPTH constructs is kept as written (source text),
  not rewritten — a bound on the stack, never reached by real math.
- "~" is itself. Markdown is not read: a "$" inside a code span opens math.
- "\\not\\in", "\\not\\equiv" drop the "\\not" (only "\\not=" is negated).
- environments are read as their cells in order; a matrix is not laid out.
- definitions are not expanded: the body of a "\\def" / "\\gdef" /
  "\\newcommand" is read where it is written, and a use of the new macro
  reads as its name. Nor is a character written by its code ("\\char").
- a newline before a lone "u", "e", "eq", "ot" in a text that holds TeX is
  read as "\\nu", "\\ne", "\\neq", "\\not".
- `fold` cannot tell "\\inf" (an infimum, kept as the word "inf") from the
  ASCII spelling of ∞, nor "psi" the unit from the letter.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from typing import NamedTuple


class Detexed(NamedTuple):
    text: str  # the plain-math rewrite of the source
    spans: list[tuple[int, int]]  # per character of `text`, its (start, end) in the SOURCE
    # the source ranges, sorted and apart, that are markup only (module docstring, MARKUP)
    markup: tuple[tuple[int, int], ...] = ()


# How many constructs with arguments (\frac, \sqrt, ^{…}, …) may nest before
# the inner source is kept as written: a bound on the recursion, not a rule of
# the rewrite (real math nests three or four deep).
_MAX_DEPTH = 16
# The longest braced argument `marks` reads as one emphasised letter's group.
_MARK_GROUP_MAX_CHARS = 48
# How far before a fraction a digit is looked for (the mixed-number rule).
_DIGIT_LOOKBACK_CHARS = 16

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
    "bmod": " mod ", "mod": " mod ", "limsup": " lim sup ", "liminf": " lim inf ",
}  # fmt: skip
_WIDE_SPACES = (
    "quad", "qquad", "enspace", "enskip", "space", "nobreakspace", "newline", "par",
    "operatorname",
)  # fmt: skip
#: spaces `math=True` reads as no space at all
_THIN_SPACES = ("thinspace", "medspace", "thickspace")
_DROPPED = (
    "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr", "Biggl",
    "Biggr", "bigm", "Bigm", "biggm", "Biggm",
    "displaystyle", "textstyle", "scriptstyle", "scriptscriptstyle", "limits", "nolimits",
    "nonumber", "notag", "hline", "centering", "noindent", "allowbreak", "nobreak", "strut",
    "mathstrut", "negthinspace", "negmedspace", "negthickspace", "tiny", "small", "normalsize",
    "large", "Large", "LARGE", "huge", "Huge", "rm", "sf", "tt", "cal", "unboldmath",
)  # fmt: skip
_WRAPPERS = (
    "text", "textbf", "textit", "texttt", "textrm", "textsf", "textnormal", "textup", "emph",
    "mathrm", "mathbf", "mathit", "mathsf", "mathtt", "mathbb", "mathcal", "mathfrak", "mathscr",
    "mathnormal", "boldsymbol", "bm", "pmb", "boxed", "fbox", "mbox", "hbox",
    "underline", "overline", "hat", "widehat", "bar", "vec", "tilde", "widetilde", "dot", "ddot",
    "check", "breve", "acute", "grave", "overrightarrow", "overleftarrow", "underbrace",
    "overbrace", "cancel", "bcancel", "xcancel", "sout", "mathop", "mathrel", "mathbin",
    "mathord", "mathopen", "mathclose", "mathpunct", "mathinner", "smash", "stackrel", "overset",
    "underset", "substack",
)  # fmt: skip
#: control word → what it is rewritten to (a word in no table keeps its name)
_WORDS: dict[str, str] = {
    **_GREEK,
    **_SYMBOLS,
    **dict.fromkeys(_WIDE_SPACES, " "),
    **dict.fromkeys(_THIN_SPACES, " "),
    **dict.fromkeys(_DROPPED, ""),
    **dict.fromkeys(_WRAPPERS, ""),
}
_FRACTIONS = ("frac", "dfrac", "tfrac", "cfrac")
_BINOMIALS = ("binom", "dbinom", "tbinom")
_DELIMITER_SIZES = ("left", "right", "middle")
_HIDDEN_ARG = ("phantom", "hphantom", "vphantom", "label", "color", "hspace", "vspace")
#: a macro whose first argument(s) name a colour: how many, and whether what
#: it colours is set as text
_COLOURED = {"textcolor": (1, False), "colorbox": (1, True), "fcolorbox": (2, True)}
_LENGTHS = ("kern", "mkern", "hskip", "mskip")
_MODULOS = {"pmod": " (mod {})", "pod": " ({})"}
#: the old font switches: "{\bf C}" is a bold C
_SWITCHES = ("bf", "bfseries", "em", "it", "itshape", "boldmath")
_COLUMN_ENVIRONMENTS = frozenset({"array", "tabular", "subarray", "alignat", "alignedat"})
#: wrappers whose argument is set as TEXT (words, spaces kept), not as math
_TEXTUAL = frozenset(
    {"text", "textbf", "textit", "texttt", "textrm", "textsf", "textnormal", "textup", "emph",
     "mbox", "hbox", "fbox", "operatorname", "tag"}
)  # fmt: skip
# `marks`: the emphasis wrappers and what one capital inside them reads as
_BOX, _BOLD = ("[", "]"), ("_", "_")
_MARKED = {
    **dict.fromkeys(("boxed", "fbox"), _BOX),
    **dict.fromkeys(
        ("textbf", "emph", "textit", "underline", "mathbf", "boldsymbol", "bm", "pmb"), _BOLD
    ),
}
_CONTROL_SYMBOLS = {" ": " ", "!": "", "(": "", ")": "", "[": "", "]": ""}
_THIN_SYMBOLS = frozenset(",;:>")
_ROOTS = {"": "√", "2": "√", "3": "∛", "4": "∜"}
# A superscript that is a mark, not a power: written without its "^".
_SCRIPT_MARKS = {"∘": "°", "°": "°", "′": "'", "′′": "''", "′′′": "'''"}
_UNBRACED_MARKS = {"circ": "°", "degree": "°", "prime": "'"}

#: The frontend's KaTeX macros, name → expansion: the twin of `KATEX_MACROS` in
#: frontend/src/components/chat/MarkdownChat.tsx
#: (tests/test_learning_tex_plain.py pins the two together). Each is read as
#: its expansion renders, "#1" as the macro's argument.
KATEX_MACROS: dict[str, str] = {
    "\\R": "\\mathbb{R}",
    "\\Z": "\\mathbb{Z}",
    "\\N": "\\mathbb{N}",
    "\\Q": "\\mathbb{Q}",
    "\\C": "\\mathbb{C}",
    "\\F": "\\mathbb{F}",
    "\\E": "\\mathbb{E}",
    "\\Pr": "\\mathbb{P}",
    "\\norm": "\\left\\lVert #1 \\right\\rVert",
    "\\abs": "\\left\\lvert #1 \\right\\rvert",
    "\\set": "\\left\\{ #1 \\right\\}",
    "\\inner": "\\left\\langle #1 \\right\\rangle",
    "\\Var": "\\operatorname{Var}",
    "\\Cov": "\\operatorname{Cov}",
    "\\Tr": "\\operatorname{Tr}",
    "\\rank": "\\operatorname{rank}",
    "\\diag": "\\operatorname{diag}",
    "\\eps": "\\varepsilon",
    "\\dx": "\\,dx",
    "\\dy": "\\,dy",
    "\\dt": "\\,dt",
}
_ARGUMENT = "#1"
_MACROS = {name[1:]: expansion for name, expansion in KATEX_MACROS.items()}

_LETTERS = re.compile(r"[A-Za-z]+")
_AFTER_WORD = re.compile(r"[ \t]*(?:\r?\n[ \t]*)?")
_BLANKS = re.compile(r"[ \t]*")
_SIMPLE = re.compile(r"[^\W_]+(?:\.[0-9]+)?|\.[0-9]+")
_ROOT_INDEX = re.compile(r"\[\s{0,4}([^\]\[{}\\$\s]{1,8})\s{0,4}\]")
_ENVIRONMENT_NAME = re.compile(r"[ \t]*\{\s{0,4}([A-Za-z]{0,24})\*?\s{0,4}\}?")
_UNBRACED_MARK = re.compile(r"\\(circ|degree|prime)(?![A-Za-z])")
_BRACE_OR_ESCAPE = re.compile(r"\\[\s\S]|[{}]")
_MATH_DELIMITER = re.compile(r"\\[\s\S]|\$+")
_ONE_CAPITAL = re.compile(r"[A-Z]")
_BARE_CAPITAL = re.compile(r"[ \t]*([A-Z])(?![A-Za-z0-9])")
_NUMBER = r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)"
# the "*" and the "[2pt]" a line break may carry
_LINE_BREAK_OPTION = re.compile(rf"\*?(?:\[[ \t]*[-+]?{_NUMBER}[ \t]*[a-z]{{2}}[ \t]*\])?")
# the length after "\kern" and its kin: "2pt", "-3mu", " 1em"
_LENGTH = re.compile(rf"(?:[ \t]*[-+]?[ \t]*{_NUMBER}[ \t]*(?:[a-z]{{2}})?)?")
_DIGIT_BEFORE = re.compile(r"[0-9](?:\s|\\[,!:;>])*\Z")
_DIGIT_AFTER = re.compile(r"(?:\s|\\[,!:;>])*[0-9]")
_COMMENT_END = re.compile(r"\n[ \t]*")
# Every character a rule reads; a run of anything else is copied as it stands.
_SPECIAL = re.compile(r"[\\${}^_&%\x08\x0c\t\r\n]")

# JSON-eaten escapes: the letter each control character was, and the tails that
# complete a control word this module knows after TAB / CR / LF.
_EATEN_LETTER = {"\x0c": "f", "\x08": "b", "\t": "t", "\r": "r", "\n": "n"}
_BRACED_WORDS = frozenset(
    {*_WRAPPERS, *_FRACTIONS, *_BINOMIALS, *_HIDDEN_ARG, *_COLOURED, *_MODULOS,
     *(name for name, expansion in _MACROS.items() if _ARGUMENT in expansion),
     "sqrt", "begin", "end", "operatorname", "tag"}
)  # fmt: skip
_KNOWN_WORDS = frozenset(
    {*_WORDS, *_BRACED_WORDS, *_DELIMITER_SIZES, *_LENGTHS, *_SWITCHES, *_MACROS, "not"}
)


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
_TEX = re.compile(r"[\\${}\x08\x0c]")

# `fold`: the ASCII spellings of math, written as the symbols. A Greek name is
# its letter only as a whole word in the macro's own spelling ("pi", "Delta");
# a digit may stand next to it ("2pi"), a letter may not.
_ASCII_SYMBOLS = {
    ">=": "≥", "<=": "≤", "!=": "≠", "->": "→", "=>": "⇒",
    "infinity": "∞", "Infinity": "∞", "inf": "∞", "sqrt": "√",
}  # fmt: skip
_ASCII_NAMES = {
    **{name: letter for name, letter in _GREEK.items() if not name.startswith("var")},
    **{name: symbol for name, symbol in _ASCII_SYMBOLS.items() if name.isalpha()},
}
_FOLD = re.compile(
    r"(?<![^\W\d_])(?:"
    + "|".join(sorted(_ASCII_NAMES, key=len, reverse=True))
    + r")(?![^\W\d_])|>=|<=|!=|->|=>"
)


def has_tex(text: str | None) -> bool:
    """A cheap test: False guarantees `detex(text)` is identity (with `marks`
    or `math` set, too). True says only that the text holds a character the
    rewrite reads (a backslash, "$", a brace, U+000C, U+0008) — the rewrite
    may still change nothing."""
    return bool(text) and _TEX.search(text) is not None


def has_math(text: str | None) -> bool:
    """Whether the text opens a math span ("$", "\\(", "\\["): False
    guarantees `math=True` changes nothing."""
    return bool(text) and ("$" in text or "\\(" in text or "\\[" in text)


def folds(text: str | None) -> bool:
    """Whether `fold=True` would change `text` AS IT STANDS (it holds an ASCII
    spelling of a math symbol). A text that holds TeX is folded after it is
    rewritten: ask `has_tex` as well."""
    return bool(text) and _FOLD.search(text) is not None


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


_CLOSERS = {"\\(": "\\)", "\\[": "\\]"}


def _math_spans(src: str) -> tuple[list[tuple[int, int, bool]], list[tuple[int, int]]]:
    """The math spans of `src`, each (content start, content end, closed),
    paired as remark-math pairs dollars: a run of dollars opens a span that
    the next run of the same length closes; "\\(" and "\\[" are closed by
    their own closer. The last span may be unclosed: it reaches the end.
    Second: the source ranges of the delimiters that open and close them."""
    spans: list[tuple[int, int, bool]] = []
    delimiters: list[tuple[int, int]] = []
    closer, start = "", 0
    for m in _MATH_DELIMITER.finditer(src):
        token = m.group()
        if not closer:
            if token[0] == "$":
                closer, start = token, m.end()
            elif token in _CLOSERS:
                closer, start = _CLOSERS[token], m.end()
            if closer:
                delimiters.append(m.span())
        elif token == closer:
            spans.append((start, m.start(), True))
            delimiters.append(m.span())
            closer = ""
    if closer:
        spans.append((start, len(src), False))
    return spans, delimiters


def _group(text: str) -> str:
    """An argument as it is written after "/", "√", "^" or "_": bare when it
    is one simple run, else in parentheses."""
    text = text.strip()
    return text if not text or _SIMPLE.fullmatch(text) else f"({text})"


def _apart(text: str) -> str:
    """`math=True`: characters no rule reads, as math sets them — no
    whitespace, every letter followed by one space."""
    return "".join(ch + " " if ch.isalpha() else ch for ch in text if not ch.isspace())


class _Scan:
    """One rewrite of one source. Every lexeme reader returns (what the lexeme
    becomes, where the next one starts), the end always past its start."""

    __slots__ = ("src", "pairs", "environments", "marks", "apart", "math", "starts", "text_until",
                 "markup", "expanding")  # fmt: skip

    def __init__(self, src: str, marks: bool, apart: bool, math=None):
        self.src = src
        self.pairs = _brace_pairs(src)
        self.environments = 0  # how many \begin are open: "&" is a cell break
        self.marks = marks
        self.apart = apart  # `math=True`: letters apart, no source whitespace, in math
        self.math, delimiters = _math_spans(src) if math is None else (math, [])
        self.starts = [span[0] for span in self.math]
        self.text_until = 0  # the end of the text wrapper being read, if any
        self.markup: list[tuple[int, int]] = delimiters
        self.expanding = math is not None  # the expansion of a frontend macro: it uses none

    # ── where the scan stands ────────────────────────────────────────────────

    def span_at(self, i: int) -> tuple[int, int, bool] | None:
        """The math span position `i` lies in, if any."""
        k = bisect_right(self.starts, i) - 1
        return self.math[k] if k >= 0 and i < self.math[k][1] else None

    def as_math(self, i: int) -> bool:
        """`math=True`, and position `i` is set as math: in a span, outside a text wrapper."""
        return self.apart and i >= self.text_until and self.span_at(i) is not None

    def mark_up(self, start: int, end: int) -> None:
        """source[start:end] is markup only (module docstring) — inside a math span."""
        if end > start and self.span_at(start) is not None:
            self.markup.append((start, end))

    def thin(self, i: int) -> str:
        """A thin space at `i`: nothing where math is read as math, else one space."""
        return "" if self.as_math(i) else " "

    # ── the pass ─────────────────────────────────────────────────────────────

    def convert(self, lo: int, hi: int, depth: int, spans: list[tuple[int, int]] | None) -> str:
        """src[lo:hi] rewritten; `spans` (the top level's) gets each character's source span."""
        src = self.src
        out: list[str] = []
        i = lo
        while i < hi:
            m = _SPECIAL.search(src, i, hi)
            j = m.start() if m else hi
            if j > i:  # a run no rule reads
                self.run(i, j, out, spans)
                i = j
                continue
            piece, end = self.lexeme(i, hi, depth)
            if piece:
                out.append(piece)
                if spans is not None:
                    spans.extend([(i, end)] * len(piece))
            i = end
        return "".join(out)

    def run(self, i: int, j: int, out: list[str], spans: list[tuple[int, int]] | None) -> None:
        """src[i:j], a run no rule reads: itself, character by character — set
        as math where `math=True` reads math."""
        if not self.as_math(i):
            out.append(self.src[i:j])
            if spans is not None:
                spans.extend((k, k + 1) for k in range(i, j))
            return
        for k in range(i, j):
            piece = _apart(self.src[k])
            if piece:
                out.append(piece)
                if spans is not None:
                    spans.extend([(k, k + 1)] * len(piece))

    def lexeme(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        ch = self.src[i]
        reader = _READERS.get(ch)
        if reader is None:
            return (_apart(ch) if self.as_math(i) else ch), i + 1
        piece, end = reader(self, i, hi, depth)
        if piece and piece[-1].isalpha() and self.as_math(i):
            piece += " "  # a letter stands apart from what follows it
        return piece, end

    # ── one-character lexemes ────────────────────────────────────────────────

    def _dropped(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        """A brace or a dollar: it shows nothing (a dollar that delimits a
        span is markup already; a brace is markup in a span)."""
        if self.src[i] != "$":
            self.mark_up(i, i + 1)
        return "", i + 1

    def _cell(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        return (" " if self.environments else "&"), i + 1

    def _percent(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        """In a CLOSED math span "%" starts a comment, to the end of its line
        or of the span; anywhere else it is itself."""
        span = self.span_at(i)
        if span is None or not span[2]:
            return "%", i + 1
        limit = min(span[1], hi)
        m = _COMMENT_END.search(self.src, i, limit)
        end = max(m.end() if m else limit, i + 1)
        self.mark_up(i, end)
        return "", end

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
        return (ch + _group(body) + self._digit_after(end, hi) if body else ""), end

    # ── control sequences ────────────────────────────────────────────────────

    def _control(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        src = self.src
        m = _LETTERS.match(src, i + 1, hi)
        if m:
            return self.word(m.group(), i, m.end(), hi, depth)
        if i + 1 >= hi:
            return "\\", i + 1  # a lone backslash at the end stays
        ch = src[i + 1]
        if ch == "\\":  # a line break, with its "*" and "[2pt]"
            end = _LINE_BREAK_OPTION.match(src, i + 2, hi).end()
            self.mark_up(i + 2, end)
            return " ", end
        if ch in _THIN_SYMBOLS:
            return self.thin(i), i + 2
        return _CONTROL_SYMBOLS.get(ch, ch), i + 2

    def _eaten(self, i: int, hi: int, depth: int) -> tuple[str, int]:
        """A control character that may be a JSON-eaten escape (module docstring)."""
        src = self.src
        ch = src[i]
        known = _EATEN_KNOWN.get(ch)
        m = (_LETTERS if known is None else known).match(src, i + 1, hi)
        if not m:
            return ("" if ch.isspace() and self.as_math(i) else ch), i + 1
        return self.word(_EATEN_LETTER[ch] + m.group(), i, m.end(), hi, depth)

    def word(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        """The control word `name`, spelled src[start:end]."""
        named = end
        end = _AFTER_WORD.match(self.src, end, hi).end()
        if name in _TEXTUAL:
            self._text_scope(end, hi)
        if name in _MACROS and not self.expanding:
            piece, end = self._macro(name, start, end, hi, depth)
            if "".join(piece.split()) != name:  # "\Var" renders as its own name
                self.mark_up(start, named)
            return piece, end
        reader = _WORD_READERS.get(name)
        if reader is not None:
            self.mark_up(start, named)
            return reader(self, name, start, end, hi, depth)
        piece = _WORDS.get(name)
        if piece is None:
            return f" {name} ", end  # unknown: its name stays readable
        self.mark_up(start, named)
        return (self.thin(start) if name in _THIN_SPACES else piece), end

    def _text_scope(self, i: int, hi: int) -> None:
        """The braced argument at `i` is set as text: `math=True` leaves it as written."""
        close = self.pairs.get(i) if i < hi and self.src[i] == "{" else None
        if close is not None:
            self.text_until = max(self.text_until, close)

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
        self.mark_up(i, i + 1)
        if close < hi:
            self.mark_up(close, close + 1)
        inner = src[i + 1 : close] if deep else self.convert(i + 1, close, depth + 1, None)
        return inner, min(close + 1, hi)

    def _skip_group(self, i: int, hi: int) -> int:
        """Past the balanced braced group at `i` (blanks before it allowed),
        which shows no text; `i` when there is none."""
        start = _BLANKS.match(self.src, i, hi).end()
        close = self.pairs.get(start) if start < hi and self.src[start] == "{" else None
        if close is None or close >= hi:
            return i
        self.mark_up(start, close + 1)
        return close + 1

    def _digit_before(self, i: int) -> str:
        """A space when a digit stands right before the lexeme at `i` (thin
        spaces between): the whole part of a mixed number is its own number."""
        before = self.src[max(0, i - _DIGIT_LOOKBACK_CHARS) : i]
        return " " if _DIGIT_BEFORE.search(before) else ""

    def _digit_after(self, end: int, hi: int) -> str:
        return " " if _DIGIT_AFTER.match(self.src, end, hi) else ""

    def _fraction(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        top, end = self.arg(end, hi, depth)
        bottom, end = self.arg(end, hi, depth)
        before, after = self._digit_before(start), self._digit_after(end, hi)
        return f"{before}{_group(top)}/{_group(bottom)}{after}", end

    def _binomial(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        top, end = self.arg(end, hi, depth)
        bottom, end = self.arg(end, hi, depth)
        return f"({top.strip()} choose {bottom.strip()})", end

    def _root(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        index = ""
        m = _ROOT_INDEX.match(self.src, end, hi)
        if m:
            index, end = m.group(1), m.end()
        body, end = self.arg(end, hi, depth)
        return _ROOTS.get(index, f"({index})√") + _group(body) + self._digit_after(end, hi), end

    def _environment(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        m = _ENVIRONMENT_NAME.match(self.src, end, hi)
        environment = ""
        if m:
            self.mark_up(end, m.end())
            environment, end = m.group(1), m.end()
        if name == "begin":
            self.environments += 1
            if environment in _COLUMN_ENVIRONMENTS:
                end = self._skip_group(end, hi)
        else:
            self.environments = max(0, self.environments - 1)
        return " ", end

    def _hidden(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        if end < hi and self.src[end] == "*":  # "\hspace*{…}"
            end += 1
        return " ", self._skip_group(end, hi)

    def _coloured(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        """A colour macro: its colour(s) show nothing; with `marks`, one
        capital it colours is a highlighted letter."""
        colours, textual = _COLOURED[name]
        for _ in range(colours):
            end = self._skip_group(end, hi)
        if textual:
            self._text_scope(_BLANKS.match(self.src, end, hi).end(), hi)
        return self._marked(_BOX, end, hi, depth) or (" ", end)

    def _length(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        after = _LENGTH.match(self.src, end, hi).end()
        self.mark_up(end, after)
        return self.thin(start), after

    def _modulo(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        body, end = self.arg(end, hi, depth)
        return _MODULOS[name].format(body.strip()), end

    def _tag(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        body, end = self.arg(end, hi, depth)
        return f" ({body.strip()})", end

    def _delimiter_size(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        if end < hi and self.src[end] == ".":  # "\left." / "\right.": the null delimiter
            self.mark_up(end, end + 1)
            end += 1
        return "", end

    def _negation(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        if end < hi and self.src[end] == "=":
            return "≠", end + 1
        return "", end

    def _marked(self, marks: tuple[str, str], end: int, hi: int, depth: int) -> tuple[str, int] | None:
        """`marks`: the ONE capital the emphasis at `end` holds, written in
        that emphasis — the bare letter, or a braced group holding it (any
        other short group: its contents). None when `marks` is off or no such
        argument follows."""
        if not self.marks:
            return None
        src = self.src
        bare = _BARE_CAPITAL.match(src, end, hi)
        if bare:
            return f"{marks[0]}{bare.group(1)}{marks[1]}", bare.end()
        close = self.pairs.get(end) if end < hi and src[end] == "{" else None
        if close is None or close >= hi or close - end > _MARK_GROUP_MAX_CHARS:
            return None
        inner, after = self.arg(end, hi, depth)
        letter = inner.strip()
        if not _ONE_CAPITAL.fullmatch(letter):
            return inner, after
        return f"{marks[0]}{letter}{marks[1]}", after

    def _emphasis(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        """An emphasis wrapper: with `marks`, one capital in it keeps its
        emphasis; any other use is the bare wrapper (dropped, contents kept)."""
        return self._marked(_MARKED[name], end, hi, depth) or ("", end)

    def _switch(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        """An old font switch ("{\\bf C}"): with `marks`, the one capital
        after it is emphasised; else the switch is dropped."""
        bare = _BARE_CAPITAL.match(self.src, end, hi) if self.marks else None
        if not bare:
            return "", end
        return f"{_BOLD[0]}{bare.group(1)}{_BOLD[1]}", bare.end()

    def _macro(self, name: str, start: int, end: int, hi: int, depth: int) -> tuple[str, int]:
        """A frontend KaTeX macro, read as its expansion renders."""
        head, argument, tail = _MACROS[name].partition(_ARGUMENT)
        apart = self.as_math(start)
        piece = _expansion(head, apart)
        if argument:
            body, end = self.arg(end, hi, depth)
            piece += body + _expansion(tail, apart)
        return piece, end


_EXPANSIONS: dict[tuple[str, bool], str] = {}


def _expansion(source: str, apart: bool) -> str:
    """A piece of a frontend macro's expansion, rewritten as math (no macro of
    the table is read inside it). Cached: the table is small and fixed."""
    key = (source, apart)
    if key not in _EXPANSIONS:
        scan = _Scan(source, False, apart, math=[(0, len(source), True)])
        _EXPANSIONS[key] = scan.convert(0, len(source), 0, None)
    return _EXPANSIONS[key]


_READERS = {
    "\\": _Scan._control,
    "$": _Scan._dropped,
    "{": _Scan._dropped,
    "}": _Scan._dropped,
    "^": _Scan._script,
    "_": _Scan._script,
    "&": _Scan._cell,
    "%": _Scan._percent,
    **dict.fromkeys(_EATEN_LETTER, _Scan._eaten),
}
_WORD_READERS = {
    **dict.fromkeys(_FRACTIONS, _Scan._fraction),
    **dict.fromkeys(_BINOMIALS, _Scan._binomial),
    "sqrt": _Scan._root,
    "begin": _Scan._environment,
    "end": _Scan._environment,
    **dict.fromkeys(_HIDDEN_ARG, _Scan._hidden),
    **dict.fromkeys(_COLOURED, _Scan._coloured),
    **dict.fromkeys(_LENGTHS, _Scan._length),
    **dict.fromkeys(_MODULOS, _Scan._modulo),
    "tag": _Scan._tag,
    **dict.fromkeys(_DELIMITER_SIZES, _Scan._delimiter_size),
    "not": _Scan._negation,
    **dict.fromkeys(_MARKED, _Scan._emphasis),
    **dict.fromkeys(_SWITCHES, _Scan._switch),
}


def _merged(ranges: list[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    """`ranges` sorted, with touching and overlapping ones joined."""
    out: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return tuple(out)


def _folded(seen: Detexed) -> Detexed:
    """`fold`: the ASCII spellings of math in `seen.text` written as the
    symbols, each symbol carrying the span of the whole spelling."""
    text, spans = seen.text, seen.spans
    out: list[str] = []
    new_spans: list[tuple[int, int]] = []
    last = 0
    for m in _FOLD.finditer(text):
        a, b = m.span()
        out.append(text[last:a])
        new_spans.extend(spans[last:a])
        symbol = _ASCII_SYMBOLS.get(m.group()) or _ASCII_NAMES[m.group()]
        out.append(symbol)
        new_spans.extend([(spans[a][0], spans[b - 1][1])] * len(symbol))
        last = b
    if not last:
        return seen
    out.append(text[last:])
    new_spans.extend(spans[last:])
    return Detexed("".join(out), new_spans, seen.markup)


def detex(text: str, *, marks: bool = False, math: bool = False, fold: bool = False) -> Detexed:
    """`text` read as the plain math it renders as (module docstring), with
    the source span of every character and the source's markup ranges.
    Identity when `has_tex(text)` is False (and, with `fold`, `folds(text)`
    too). Never raises on a str. `marks`, `math`, `fold`: the leak detector's
    three options (module docstring, THREE OPTIONS)."""
    text = text or ""
    if has_tex(text):
        spans: list[tuple[int, int]] = []
        scan = _Scan(text, marks, math)
        seen = Detexed(scan.convert(0, len(text), 0, spans), spans, _merged(scan.markup))
    else:
        seen = Detexed(text, [(i, i + 1) for i in range(len(text))])
    return _folded(seen) if fold else seen


def read_as_math(text: str | None) -> str:
    """A plain text read as `math=True` reads a run inside a math span: no
    whitespace, every letter followed by one space ("PV = nRT" is
    "P V =n R T "). The leak detector reads a key that looks like math this
    way (learning/leak_views.py); it holds no TeX to rewrite."""
    return _apart(text or "")


def plain(text: str | None) -> str:
    """`detex(text or "").text`."""
    return detex(text or "").text
