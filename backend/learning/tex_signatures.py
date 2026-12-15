"""What KaTeX parses, as learning/tex_spans.py's grammar reads it (spec §13
A173, round 3). Data only, pure, stdlib only.

`SIGNATURES` maps each control word the grammar accepts to the arguments it
takes, one letter each:

    a  a math argument: a braced group, one character, or a control word
       that takes none
    o  an optional "[…]" argument
    t  a braced argument set as text
    c  a braced colour KaTeX accepts (`COLOUR`)
    l  a braced length with a unit KaTeX accepts (`LENGTH`)
    L  the same length, unbraced ("\\kern2pt")
    d  a delimiter ("\\big(")
    n  some token must follow ("\\not=")

"\\left", "\\right", "\\middle", "\\begin" and "\\over" are read by the grammar
itself and listed with no arguments. A word that is not here makes its span
"in doubt": nothing in it is taken to be hidden.

Every entry is checked against the frontend's KaTeX by
tests/test_learning_tex_spans.py, through the record
tests/fixtures/katex_visibility.json that scripts/katex_visibility.py writes
(its header says how to re-run it): a word KaTeX cannot parse with this
signature may not be listed.
"""

from __future__ import annotations

import re

from learning.tex_tables import (
    _BINOMIALS,
    _FRACTIONS,
    _GREEK,
    _SYMBOLS,
    _THIN_SPACES,
)

#: KaTeX's colour check (src/parseNode: `/^(#[a-f0-9]{3}|#?[a-f0-9]{6}|[a-z]+)$/i`)
COLOUR = re.compile(r"#[0-9a-fA-F]{3}|#?[0-9a-fA-F]{6}|[A-Za-z]+")
#: a length with one of KaTeX's units (src/units.js)
LENGTH = re.compile(
    r"[ \t]*[-+]?[ \t]*(?:[0-9]+\.?[0-9]*|\.[0-9]+)[ \t]*"
    r"(?:pt|mm|cm|in|bp|pc|dd|cc|nd|nc|sp|px|ex|em|mu)"
)
DELIMITER_SYMBOLS = frozenset("()[]|./")
DELIMITER_WORDS = frozenset(
    {"langle", "rangle", "lvert", "rvert", "lVert", "rVert", "vert", "Vert", "lfloor", "rfloor",
     "lceil", "rceil", "uparrow", "downarrow", "updownarrow", "Uparrow", "Downarrow", "lbrace",
     "rbrace", "lbrack", "rbrack", "backslash"}
)  # fmt: skip
#: environment → "" or "columns" (a column spec follows "\\begin{array}")
ENVIRONMENTS = {
    "aligned": "", "gathered": "", "matrix": "", "pmatrix": "", "bmatrix": "", "Bmatrix": "",
    "vmatrix": "", "Vmatrix": "", "smallmatrix": "", "cases": "", "array": "columns",
}  # fmt: skip
#: commands allowed inside a text argument, and the characters after a backslash there
TEXT_WORDS = frozenset({"text", "textbf", "textit", "textrm", "textsf", "texttt", "textnormal", "emph"})
TEXT_SYMBOLS = frozenset(" ,;:!%&_{}#$")

#: functions KaTeX sets upright, their names shown (tex_plain keeps them as words)
_FUNCTIONS = (
    "sin", "cos", "tan", "sec", "csc", "cot", "arcsin", "arccos", "arctan", "sinh", "cosh",
    "tanh", "coth", "log", "ln", "lg", "exp", "lim", "max", "min", "sup", "inf", "det", "dim",
    "ker", "deg", "gcd", "arg", "hom",
)  # fmt: skip

#: the control words that may stand as an argument without braces ("\\frac\\pi2",
#: "x^\\prime"): one symbol each. A function, a space, a size, a style or a
#: macro there is a KaTeX parse error, so any other word makes the span in doubt.
ARGUMENT_WORDS = frozenset(
    {*(name for name in _GREEK), "infty", "partial", "nabla", "ell", "hbar", "prime", "circ",
     "cdot", "times", "pm", "mp", "ast", "div", "cup", "cap", "emptyset", "varnothing", "forall",
     "exists", "perp", "angle", "bullet"}
)  # fmt: skip

SIGNATURES: dict[str, str] = {
    **dict.fromkeys(_GREEK, ""),
    **dict.fromkeys(_SYMBOLS, ""),
    **dict.fromkeys(_THIN_SPACES, ""),
    **dict.fromkeys(_FUNCTIONS, ""),
    **dict.fromkeys(("quad", "qquad", "enspace", "space", "nobreakspace"), ""),
    **dict.fromkeys(("big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "biggl",
                     "biggr", "Biggl", "Biggr", "bigm", "Bigm", "biggm", "Biggm"), "d"),  # fmt: skip
    **dict.fromkeys(("displaystyle", "textstyle", "scriptstyle", "scriptscriptstyle"), ""),
    **dict.fromkeys(("negthinspace", "negmedspace", "negthickspace", "mathstrut", "enskip",
                     "allowbreak", "nobreak", "newline", "nonumber", "notag", "tiny", "small",
                     "normalsize", "large", "Large", "LARGE", "huge", "Huge"), ""),  # fmt: skip
    **dict.fromkeys(("rm", "sf", "tt", "bf", "it", "cal"), ""),
    **dict.fromkeys(("text", "textbf", "textit", "texttt", "textrm", "textsf", "textnormal",
                     "emph", "textup", "hbox", "fbox", "operatorname"), "t"),  # fmt: skip
    **dict.fromkeys(("mathrm", "mathbf", "mathit", "mathsf", "mathtt", "mathbb", "mathcal",
                     "mathfrak", "mathscr", "mathnormal", "boldsymbol", "bm", "pmb", "boxed",
                     "underline", "overline", "hat", "widehat", "bar", "vec", "tilde",
                     "widetilde", "dot", "ddot", "check", "breve", "acute", "grave",
                     "overrightarrow", "overleftarrow", "underbrace", "overbrace", "cancel",
                     "bcancel", "xcancel", "mathop", "mathrel", "mathbin", "mathord",
                     "mathopen", "mathclose", "mathpunct", "mathinner"), "a"),  # fmt: skip
    **dict.fromkeys(("stackrel", "overset", "underset"), "aa"),
    "smash": "oa",
    **dict.fromkeys((f for f in _FRACTIONS if f != "genfrac"), "aa"),  # genfrac: in doubt
    **dict.fromkeys(_BINOMIALS, "aa"),
    "sqrt": "oa",
    **dict.fromkeys(("phantom", "hphantom", "vphantom"), "a"),
    "hspace": "l",
    "color": "c",
    "textcolor": "ca",
    "colorbox": "ct",
    "fcolorbox": "cct",
    **dict.fromkeys(("kern", "mkern", "hskip", "mskip"), "L"),
    **dict.fromkeys(("pmod", "pod", "mod"), "a"),
    "not": "n",
    "surd": "",
    "lparen": "",
    "rparen": "",
    # the frontend's macros (tex_tables.KATEX_MACROS)
    **dict.fromkeys(("R", "Z", "N", "Q", "C", "F", "E", "Pr", "Var", "Cov", "Tr", "rank", "diag",
                     "eps", "dx", "dy", "dt"), ""),  # fmt: skip
    **dict.fromkeys(("norm", "abs", "set", "inner"), "a"),
    # read by the grammar itself
    **dict.fromkeys(("left", "right", "middle", "begin", "over"), ""),
}
