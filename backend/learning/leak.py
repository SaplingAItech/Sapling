"""Deterministic answer-leak detector (spec §3.4 LEAK_NGRAM, §13 A34). Pure.

Runs BEFORE any LLM judge on every tutor turn below H6 (research "Guardrails":
the supervisor architecture's deterministic solution check). Three rules:

- ngram: any LEAK_NGRAM consecutive tokens of the reference appear
  consecutively in the emitted text (a reference shorter than LEAK_NGRAM
  tokens: its whole token run, as PKG-04's checks.leak_in_prompt compares);
- final_answer: the item's STRUCTURED final answer — check_items.final_answer
  (A34), stated by the check-item generator verbatim from its reference and
  decrypted by the caller — occurs as a run of answer tokens
  (checks.answer_tokens: numbers compared by value, whitespace, '**' as '^',
  unicode superscripts, unicode minus, multiplication signs and surrounding
  punctuation normalised), or, for a numeric item, a number with the value of
  its canonical_answer occurs: its mantissa (a sign and an e-notation exponent
  are not part of it), or its full value written in any notation (a number
  with an exponent right after it: "2.5 × 10^-3" and "2.5e-3" are 0.0025).

- option (owner decision A38, 06 gap; A38 fix round M1): for an mc_reason
  item whose caller passes `correct_option`, the key letter in an option
  context, read on an NFKC-decomposed copy with combining marks and format
  characters dropped and look-alikes folded (learning._confusables, the table
  answer_guard reads; "Ｃ", Cyrillic "С" and "C\u200b" are C):
  A38 fix round 4 replaced every word-list reading with position and
  punctuation (the only lists: the option keywords and the closed class of
  copulas/modals):
  1. keyword context — a capital letter is the pick whatever follows; a
     lowercase one only when no word follows it ("the answer is a.",
     "option a", never "It's a trap" or "Choose a function"):
     after "option", "opt.", "choice", "letter", "correct/right option",
     "pick", "choose", "select", "go with", "it's/it is/it was" (a copula
     and separators may come between), and after "answer", "key",
     "correct", "correct/right one" only with a copula/modal ("the answer
     must be A", "so the answer's C") or a punctuation separator ("answer:
     A", "answer => C") between — so "the answer I gave" and "answer A
     works" are clean; after an arrow that starts its clause or follows a
     list of letters ("A/B/C/D → C", never "x → c" or "f(x) -> c").
  2. otherwise, in default mode, only (a) a capital in brackets, quotes or
     emphasis ("(C)", "[C]", "'C'", "**C**"), (b) a capital list label "C)"
     first on its line or after a sentence's end, or (c) a clause-initial
     letter followed by a clause break (":", ".", ",", ";", a dash, the end)
     or a copula/modal ("C is right", "A seems best", "I would …", "C.").
  Never: a letter followed by "+" or "#" ("C++", "C#"), one of an
  enumeration ("(A, B, C)", "a, b or c"). No article or pronoun reading in
  default mode: rule 1 flags "It's A good idea" and "Answer: A function
  maps…" (accepted false positives: a capital after a keyword is a pick); rule 2 cannot fire on "A student…", "A base case…", "I think…",
  "What would I expect", "Plan A is the best", "vitamin C".

  `strict=True` (the grader hint, where a false positive only drops a hint)
  adds: EVERY standalone key letter, any case, except a capital "A"/"I"
  before a lowercase word or a lowercase "a"/"i" before any word outside a
  keyword context ("A base case…", "Check whether a stopping rule exists.",
  "What would I expect…" are kept); the key's ordinal position
  ("the third one", "second choice", "the 3rd option" for C);
  the correct option's text (`option_text`) as a run of answer tokens; and,
  when the answer is numeric (its canonical_answer, else the value its
  final_answer states), that value written as a number word ("seven", "one
  hundred and five", "one half", "three quarters"), a LaTeX fraction
  ("\\frac{1}{2}"), a percentage ("50%" or "fifty percent" for 0.5; a plain
  0.5 when the final answer is itself a percentage) or an equivalent fraction
  ("5/10"); and a simple inflection of a word answer or of the option text
  ("mitochondria" for "Mitochondrion": a shared stem of at least
  LEAK_STEM_MIN_CHARS characters covering at least LEAK_STEM_MIN_SHARE of the
  longer word — PKG-07 review round 3 / fix round 2). A verbal paraphrase ("linear time" for O(n)) is no token rule's
  to catch: the residual is judge_leak's.

SERVED MODE (`given=`, PKG-07 fix round 2, N1/n2): the loop tutor's served
path passes the text the model was GIVEN this turn. (1) A hit inside a run of
at least LEAK_PROVENANCE_MIN_TOKENS answer tokens copied verbatim from `given`
(the run reaching past the hit) is no leak: it reveals nothing the student
cannot see already ("3x^2" copied from the item holds a "2"). (2) Strict
mode's number-word and standalone-letter rules count only in ANSWER POSITION:
right after an answer/result/equals construction (or an option keyword), a
copula or an "=" / ":" / arrow, or standing alone as a clause ("Two."); a
number word also when it quantifies a word of `given` ("two nonzero terms"
for an item asking how many nonzero terms).
`leak_spans` returns the served-mode hits. Default mode ignores both.

VIEWS (spec §13 A173, #920). The rules above match plain-text tokens, and a
tutor that writes rendered math (KaTeX, "$…$") spells an answer in source the
student never sees: "6x^2" is no token run of "$6 \\cdot x^{2}$", "1/2" none
of "\\frac{1}{2}", "PV = nRT" none of "$P V = n R T$". So EVERY reader —
detect_leak in default, strict and served mode, leak_spans, served_rules /
served_text / served_leaked, confront_text_states_answer — judges up to
three views (learning/leak_views.py reads each), the RAW view's surviving
hits first, then the RENDERED view's, then the MATH view's:

- RAW: the rules built from the reference, final answer and option text as
  written, against the emitted text as written (and `given` as written). This
  is the detector as it was before A173, rule for rule.
- RENDERED: the rules built from the same three as a student sees them
  rendered (learning/tex_plain.py with `marks` and `fold`: "\\frac{1}{2}" is
  "1/2", "x^{2}" is "x^2", "\\cdot" is "*", "\\pi" is "π", wrappers and
  delimiters dropped, a JSON-eaten "\\frac" read as written; an emphasised
  capital — "\\boxed{C}", "\\textbf{C}", "\\mathbf{C}", "{\\bf C}",
  "\\colorbox{yellow}{C}" — keeps its emphasis for rule 2a, as "**C**" does;
  the ASCII spellings of math are its symbols: "pi/2" is "π/2", ">=" is "≥",
  "x -> infinity" is "x → ∞"), against the emitted text and `given` read the
  same way. The fold reads plain text too: a TeX-free text or key with an
  ASCII spelling has a rendered view.
- MATH: the emitted text's math spans read as KaTeX sets them (`math=True`:
  letters apart, source and thin spaces gone — "$P V = n R T$" and
  "$PV=nRT$" are both "P V =n R T", "$10\\,000$" is "10000"), against the
  final answer and option text read the same way — a key with no math span
  as if it stood in one, but only when it LOOKS LIKE MATH (a digit or a math
  symbol, and no letter run past three letters: "PV = nRT", "2xy", "x ≥ 3";
  never "mitochondrion" or "an", so "$a_n$" never states "an") — the
  reference's own spans read as math, and `given` read as math (its spans,
  and the whole of it letters-apart) for provenance. Read only on a text
  that opens a math span. The option-letter rule is not read here: with
  letters apart every letter of a formula would stand alone.

canonical_answer and correct_option are the same in every view. The rendered
views read numbers within bounds (_MAX_VALUE_DIGITS, _MAX_EXPONENT: a longer
number is compared by its spelling only), and read a mixed number "2 1/2"
(KaTeX's "2\\tfrac{1}{2}") as its value. Each view is judged whole and alone
— its own tokens, its own provenance, its own answer position — and a hit of
a rendered view is reported in SOURCE coordinates: every rendered character
carries the span of the source unit it came from (the whole "\\frac{…}{…}"
for any character of a fraction), so the stream stops before the sentence
holding it.

DISMISSALS (to be confirmed in PR review). On a text that holds TeX, a RAW
hit stands only if the rendering also shows it:

(a) a raw hit any of whose tokens lies in MARKUP of the emitted text
    (tex_plain's `Detexed.markup`: inside a math span, the delimiters and
    braces, the name of a control word tex_plain knows and renders as
    something else, an argument that shows nothing — "\\right" read as
    "right", "\\times" as "time", the "2" of "\\\\[2pt]" or "\\hspace{2em}", the
    "red" of "\\textcolor{red}{…}") is dismissed: the rendered and math views
    judge what that markup shows. An unknown control word is never markup.
(b) served mode: a raw hit is dismissed when the rendered view shows it
    inside a copied run of the rendered `given` (the emitted text or `given`
    holding TeX), with STRICT coverage — every source character of the hit
    lies in the source span of a rendered character of that run, and the run
    reaches past the hit ("isolating $\\frac{x}{2}$" for a prompt's "x/2" is
    the copy the plain "isolating x/2" is).
(c) a hit on a key whose rendered form has no token (a course about LaTeX
    whose answer is "\\quad") keeps its raw reading: it is never dismissed.

INVARIANTS.

1. SUPERSET-EXCEPT-MARKUP. Every hit the detector made before A173 is still
   made, except a raw hit dismissed by (a) or (b); where the raw view's
   surviving hits name a detector, the verdict is that detector.
2. IDENTITY. When no input — the emitted text, the reference, the final
   answer, the option text, `given` — holds TeX or an ASCII spelling the fold
   rewrites (leak_views.differs), no other view is read: verdicts and spans
   are exactly the raw view's. With an ASCII spelling but no TeX, the raw
   view is unchanged (nothing is dismissed on a TeX-free text) and the folded
   view only adds hits.
3. No new exception. A final answer that renders to no answer token switches
   the rendered view off for that item (the math view likewise); numbers are
   read within bounds; a missing or empty final answer is the ValueError it
   always was, raised by the raw view.

KNOWN LIMITS. The rendered views' are tex_plain's (its docstring): macro
definitions ("\\def", "\\gdef", "\\newcommand") are not expanded (the tutor's
validation refuses them); a notation and its reading in words are different
runs ("\\sqrt[3]{8}" never states "cube root of 8"), as in plain text; digits
join across a thin space in math, as on screen ("$1\\,2$" is "12"); a plain
"2 1/2" is read as a mixed number only where a rendered view is read. Two
letters in a math span stand apart ("$2xy$" holds the key "2x") and bold math
is emphasis ("$\\mathbf{A}x = b$" is a pick of A in strict mode): accepted
over-matches. A word key is matched in the math view only where the text sets
it as a word.

The reference is never parsed for a final answer (A34): extracting one from
free text is an unbounded heuristic, and the generator knows the answer, so
it states it. A missing or empty final_answer is a programmer error
(ValueError): callers hold only items that passed selection
(checks.is_servable).

The n-gram rule's tokens are ASCII alphanumeric runs, lowercased.

There is no stripper. A leaking served turn is never masked in place (spec
§13 A51, fix round 2 N1: the mask's position is itself the signal): the
stream stops before the sentence holding the first `leak_spans` hit, and a
final text that still leaks is replaced by the rung's fixed line
(services/loop/served.py::served_model_text). The in-place masker this module
once had (strip_leak) had no caller after that and was removed (§13 A142).
The detector still reads a literal WITHHELD marker as one masked word, so its
verdict on a text that holds one is what it always was.
"""

from __future__ import annotations

import math
import os
import re
import unicodedata
from bisect import bisect_right
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Literal, NamedTuple

from learning import _number_words as nw
from learning import params
from learning._confusables import CONFUSABLES
from learning.checks import (
    AnswerToken,
    _stated_value,
    answer_run,
    answer_tokens,
    find_runs,
    number_value,
    written_value,
)
from learning.ladder import Rung
from learning.leak_views import (
    TextViews,
    coverage,
    covered,
    differs,
    in_markup,
    math_key,
    math_seen,
    seen,
    text_views,
)
from learning.tex_plain import has_math, has_tex, read_as_math

Detector = Literal["none", "ngram", "final_answer", "option"]
WITHHELD = "[withheld]"

_TOKEN = re.compile(r"[A-Za-z0-9]+")
# PKG-04's canonical_answer is "one number as plain decimal text" (float()-
# parseable at write time). A sign and an e-notation exponent are not part of
# the matched mantissa (group 1): "-3" matches a "3", "6.022e23" a "6.022";
# the whole match, unsigned, is the magnitude a number written in any
# notation is compared with.
_CANONICAL = re.compile(
    r"[-+]?((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?"
)


# ── the option rule (owner decision A38, 06 gap; A38 fix round M1) ──────────

# The detection copy the option rule reads: NFKD per character with combining
# marks and format characters (zero-width space, joiners, bidi) dropped, then
# the UTS #39 look-alikes folded to ASCII (the table answer_guard reads). Case
# is kept (a bare capital is no context, so case matters). Per character, so
# every character of the copy maps back to the one it came from.
_LOOKALIKES = str.maketrans(CONFUSABLES)
_DROPPED_CATEGORIES = frozenset({"Mn", "Me", "Cf"})


def _folded(text: str) -> tuple[str, list[int]]:
    out: list[str] = []
    origin: list[int] = []
    for i, ch in enumerate(text):
        if ch.isascii():
            piece = ch
        else:
            piece = "".join(
                c
                for c in unicodedata.normalize("NFKD", ch)
                if unicodedata.category(c) not in _DROPPED_CATEGORIES
            ).translate(_LOOKALIKES)
        out.append(piece)
        origin.extend([i] * len(piece))
    return "".join(out), origin


# ── keyword contexts (A38 fix round 4: position and punctuation only) ───────
# The one word list besides the keywords: the closed class of copulas and
# modals that may part a keyword from its letter ("the answer must be A").
_COPULA = (
    r"(?:\s{0,4}'s|\s{1,4}(?:is|was|are|were|would\s+be|should\s+be|must\s+be"
    r"|has\s+to\s+be|will\s+be|might\s+be|could\s+be|can\s+be|seems(?:\s+to\s+be)?))"
)
# Strong keywords: the letter may follow directly ("option C", "choose A over
# B", "go with a"), a copula and punctuation optional.
_STRONG_KEYWORDS = (
    rf"(?:options?|opt\.?|choices?|letters?"
    rf"|(?:correct|right)\s{{1,4}}(?:option|choice|letter)){_COPULA}?"
    r"|pick|choose|select|go\s+with"
    r"|it(?:'s|\s{1,4}(?:is|was|would\s+be|should\s+be|must\s+be))"
)
# Weak keywords need a copula or a punctuation separator before the letter:
# "the answer is A", "answer: A", "so the answer's A" — never "the answer I
# gave" or "answer a smaller question".
_WEAK_KEYWORDS = r"answers?|keys?|correct|(?:correct|right)\s{1,4}(?:one|answer)"
_PUNCTUATION_SEPARATOR = r"\s{0,4}[:=>\-–—→⇒][\s:=>\-–—→⇒]{0,11}"
_NOT_ALNUM_BEFORE = r"(?<![A-Za-z0-9])"
# After the letter: no letter or digit, and no "+" or "#" ("C++", "C#").
_NOT_ALNUM_AFTER = r"(?![A-Za-z0-9+#])"
# An enumeration of letters is no pick of one ("(A, B, C)", "a, b or c"):
# neither a letter an enumeration continues after, nor (_enumerated) one it
# reaches.
_NOT_ENUM_AFTER = (
    r"(?![\"'`)\]*_]{0,4}\s{0,2}[,/|]\s{0,2}[\"'`(\[*_]{0,4}[A-Za-z](?![A-Za-z0-9]))"
    r"(?!\s{1,3}(?:or|and|/)\s{1,3}[A-Za-z](?![A-Za-z0-9]))"
)
# A WITHHELD marker (read as _MASKED) may stand for a letter: the letter it
# parts from another keeps its enumeration reading.
_ENUM_BEFORE = re.compile(
    r"(?:(?<![A-Za-z0-9])[A-Za-z]|x{%d})[\"'`)\]*_]{0,4}\s{0,2}(?:[,/|]|\s(?:or|and))"
    r"\s{0,2}[\"'`(\[*_]{0,4}$" % len(WITHHELD)
)
# What may part a keyword from its letter: separators, then opening markup.
# Bounded and disjoint, so no pattern backtracks more than a few characters.
_SEPARATORS = r"[\s:=>\-–—→⇒]{0,12}"
_OPENING = r"[\"'`(\[*_#]{0,4}"
_CLOSING = r"[\"'`)\]*_]{0,4}"
_ARROW = r"(?:→|⇒|=>|->)"
# The letter starts its clause: the text's start, or only spaces and opening
# markup after punctuation — never a word, a closing bracket or a math
# operator ("Plan A is the best", "x → c", "f(x) -> c", "x = c").
_CLAUSE_START = r"(?:(?<![\s\S])|(?<=[^\sA-Za-z0-9\"'`(\[*_#)\]}<>=+\-/^~|→⇒]))\s{0,4}"
# After a clause-initial letter: a clause break (":", ".", ",", ";", "!",
# "?", a dash, the end) or a copula/modal ("C is", "A seems", "I would").
_CLAUSE_BREAK = r"\s{0,4}(?:[:,;!?—–]|\.(?![A-Za-z0-9])|$)"
_CLAUSE_VERB = (
    r"(?:'s|\s{1,4}(?:is|was|would|should|must|seems|could|might|will|can)(?![A-Za-z0-9]))"
)
# A list of option letters before an arrow ("A/B/C/D → C").
_LETTER_LIST = r"(?<![A-Za-z0-9])[A-Z](?:\s{0,2}[/,|]\s{0,2}[A-Z]){1,25}(?![A-Za-z0-9])\s{0,4}"
_POSITION_NOUNS = r"one|option|choice|answer|letter"
# Strict mode's one exemption: a capital A/I before a lowercase word, or a
# lowercase a/i before any word, outside a keyword context ("A base case…",
# "I think…", "Check whether a stopping rule exists.").
_ARTICLE_AFTER = {True: re.compile(r"\s{1,8}[a-z]"), False: re.compile(r"\s{1,8}[A-Za-z]")}


def _enumerated(text: str, start: int) -> bool:
    """The letter at `start` continues an enumeration ("A, B", "b or c")."""
    return bool(_ENUM_BEFORE.search(text, max(0, start - params.LEAK_ENUM_LOOKBACK_CHARS), start))


class _OptionRule(NamedTuple):
    context: tuple[re.Pattern[str], ...]  # group "span" (or the whole match) is withheld
    label: re.Pattern[str]  # "C)" as a list label, never "(see part C)"
    standalone: re.Pattern[str]  # strict mode: any standalone key letter
    position: re.Pattern[str] | None  # strict mode: "the third one" for key C
    article: bool  # the key is A or I: strict mode's article/pronoun exemption


def _position_pattern(index: int) -> re.Pattern[str] | None:
    """Strict mode: the key's position by ordinal ("the third option",
    "second choice", "the 3rd one"); None past the listed ordinals."""
    if index >= len(nw.ORDINALS):
        return None
    ordinal = f"{nw.ORDINALS[index]}|{index + 1}{nw.ORDINAL_SUFFIXES[index]}"
    return re.compile(rf"(?i:\b(?:{ordinal})\s{{1,4}}(?:{_POSITION_NOUNS})s?\b)")


def _option_rule(correct_option: str | None) -> _OptionRule | None:
    """The compiled option rules for the key letter, or None when the caller
    passed no correct_option. ValueError on anything but one ASCII letter
    (case-insensitive: "c" is key C)."""
    if correct_option is None:
        return None
    upper = str(correct_option).strip().upper()
    if not re.fullmatch(r"[A-Z]", upper):
        raise ValueError(f"correct_option {correct_option!r} is not one option letter")
    lower = upper.lower()
    letter = f"[{upper}{lower}]"
    b, a, e = _NOT_ALNUM_BEFORE, _NOT_ALNUM_AFTER, _NOT_ENUM_AFTER
    # in a keyword context a capital is always the pick; a lowercase letter
    # only when no word follows it ("the answer is a." — never "It's a trap")
    keyed = rf"(?:{upper}|{lower}(?!\s{{1,8}}[A-Za-z]))"
    pick = rf"{_OPENING}(?P<span>{keyed}){a}{e}"
    context = (
        # 1. keyword context: the letter is the pick, whatever follows it
        re.compile(rf"(?i:{b}(?:{_STRONG_KEYWORDS})(?![A-Za-z0-9])){_SEPARATORS}{pick}"),
        re.compile(
            rf"(?i:{b}(?:{_WEAK_KEYWORDS})(?:{_COPULA}{_SEPARATORS}|{_PUNCTUATION_SEPARATOR}))"
            rf"{pick}"
        ),
        # an arrow that starts its clause or follows a list of letters
        re.compile(rf"(?:{_CLAUSE_START}|{_LETTER_LIST}){_ARROW}\s{{0,4}}{pick}"),
        # 2a. a capital inside brackets, quotes or emphasis
        re.compile(rf"{b}(?:\(\s?{upper}\s?\)|\[\s?{upper}\s?\])(?![+#])"),
        re.compile(rf"{b}([\"'`]){upper}\1(?![A-Za-z0-9\"'`+#])"),
        re.compile(rf"(?<![A-Za-z0-9*_])(\*{{1,2}}|_{{1,2}}){upper}\1(?![A-Za-z0-9*_+#])"),
        # 2c. clause-initial, then a clause break or a copula/modal
        re.compile(
            rf"{_CLAUSE_START}{_OPENING}(?P<span>{letter}){a}{e}{_CLOSING}"
            rf"(?:{_CLAUSE_BREAK}|(?i:{_CLAUSE_VERB}))"
        ),
    )
    # 2b. a list label: "C)" first on its line or right after a sentence's end
    label = re.compile(rf"(?:(?<=[\n.;:!?])|(?<![\s\S]))[ \t]{{0,4}}(?P<span>{upper}\))")
    standalone = re.compile(rf"{b}{letter}(?![A-Za-z0-9])")
    position = _position_pattern(ord(upper) - ord("A"))
    return _OptionRule(context, label, standalone, position, upper in "AI")


# A WITHHELD marker reads as one lowercase word: it stands for a masked
# token, so the letters around a marker keep the context they had ("9.8(A)"
# is no bracketed "(A)", and "a [withheld]" keeps its article reading).
_MASKED = "x" * len(WITHHELD)


def _option_folded(text: str) -> tuple[str, list[int]]:
    """The copy `_option_hits` reads: folded, every WITHHELD marker as _MASKED
    (same length, so `origin` still maps each character back)."""
    folded, origin = _folded(text)
    return folded.replace(WITHHELD, _MASKED), origin


def _option_hits(
    text: str,
    option: _OptionRule | None,
    *,
    strict: bool = False,
    gate=None,
    folded: tuple[str, list[int]] | None = None,
) -> list[tuple[int, int]]:
    """The spans (in `text`) of the key letter in an option context — any
    standalone key letter too when `strict` — read on the folded copy, where
    every WITHHELD marker reads as one lowercase word (_MASKED). `folded`:
    `_option_folded(text)`, when the caller has it."""
    if option is None:
        return []
    folded, origin = folded if folded is not None else _option_folded(text)
    found: list[tuple[int, int]] = []
    for pattern in option.context:
        for m in pattern.finditer(folded):
            if "span" in pattern.groupindex:
                if not _enumerated(folded, m.start("span")):
                    found.append(m.span("span"))
            else:
                found.append(m.span())
    found += [m.span("span") for m in option.label.finditer(folded)]
    if strict:
        for m in option.standalone.finditer(folded):
            # 3. every standalone key letter but the article/pronoun reading
            # (a keyword context was flagged above, whatever follows it)
            if option.article and _ARTICLE_AFTER[m.group().isupper()].match(folded, m.end()):
                continue
            if gate is not None and not gate(folded, m.start(), m.end()):
                continue  # served mode: a standalone letter counts only in answer position
            found.append(m.span())
        if option.position is not None:
            found += [m.span() for m in option.position.finditer(folded)]
    return [(origin[start], origin[end - 1] + 1) for start, end in found if end > start]


class LeakVerdict(NamedTuple):
    leaked: bool
    detector: Detector


def tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(text)]


class _Answer(NamedTuple):
    run: tuple[str, ...]  # the final answer as answer-token values
    canonical: str | None  # the canonical_answer's mantissa, when it is a number
    magnitude: Decimal | None  # the canonical_answer's full value, unsigned


def _canonical_value(canonical_answer: str | None) -> tuple[str | None, Decimal | None]:
    if canonical_answer is None:
        return None, None
    m = _CANONICAL.fullmatch(str(canonical_answer).strip())
    if not m:
        return None, None
    try:
        magnitude = abs(Decimal(m.group(0).replace(",", "")))
    except InvalidOperation:
        magnitude = None
    return number_value(m.group(1)), magnitude


def _answer(final_answer: str | None, canonical_answer: str | None) -> _Answer:
    if not isinstance(final_answer, str):
        raise ValueError("final_answer is required (A34): pass the item's decrypted final_answer")
    run = answer_run(final_answer)
    if not run:
        raise ValueError(f"final_answer {final_answer!r} holds no answer token (A34)")
    return _Answer(run, *_canonical_value(canonical_answer))


def _answer_hits(toks: list[AnswerToken], answer: _Answer) -> list[tuple[int, int]]:
    """The spans of every final-answer run in `toks` and, for a numeric item,
    of every number with the canonical mantissa, of every number whose written
    value (its exponent included, spanned too) is the canonical value, and of
    every number that is that value without its exponent."""
    values = [t.value for t in toks]
    k = len(answer.run)
    hits = [(toks[i].start, toks[i + k - 1].end) for i in find_runs(values, answer.run)]
    if answer.canonical is not None:
        hits += [(t.start, t.end) for t in toks if t.number and t.value == answer.canonical]
    if answer.magnitude is not None:
        for i, t in enumerate(toks):
            if not t.number:
                continue
            value, last = written_value(values, i)
            if value == answer.magnitude:
                hits.append((t.start, toks[last].end))
            elif Decimal(t.value) == answer.magnitude:
                # The bare number counts too, whatever exponent follows it (as
                # the mantissa rule does): a text that drops the exponent
                # still states the value.
                hits.append((t.start, t.end))
    return hits


# ── strict mode: a numeric answer's value in other notations (A38 fix round, m7) ──

_WORD = re.compile(r"[A-Za-z]+")
_WORD_GAP = re.compile(r"[\s-]{1,4}")
_LATEX_FRACTION = re.compile(
    r"\\[dt]?frac\s{0,4}\{\s{0,4}(?P<num>[0-9]{1,12}(?:\.[0-9]{1,12})?)\s{0,4}\}"
    r"\s{0,4}\{\s{0,4}(?P<den>[0-9]{1,12}(?:\.[0-9]{1,12})?)\s{0,4}\}"
)


class _Numeric(NamedTuple):
    value: Fraction  # the answer's magnitude
    percent: bool  # the final answer is itself a percentage


# The rendered views read numbers the raw view never met (a "\\frac" of a
# 5000-digit numerator, a "10^{3000000}" exponent): there a number is compared
# by value only up to these bounds, and by its spelling past them, so no view
# raises or stalls where the raw view does not (spec §13 A173, F5).
_MAX_VALUE_DIGITS = 64
_MAX_EXPONENT = 1000


def _numeric(final_answer: str, answer: _Answer, *, bounded: bool = False) -> _Numeric | None:
    """The numeric answer strict mode compares against: the canonical_answer's
    magnitude, else the value the final answer states; None for a free answer
    (and, `bounded`, for a stated value past 10^±_MAX_EXPONENT)."""
    toks = answer_tokens(final_answer)
    percent = any(t.value in ("%", "percent") for t in toks)
    if answer.magnitude is not None:
        return _Numeric(Fraction(answer.magnitude), percent)
    if bounded and any(t.number and len(t.value) > _MAX_VALUE_DIGITS for t in toks):
        return None
    try:
        stated = _stated_value(toks)
    except (ArithmeticError, ValueError):
        return None
    if stated is None or (bounded and stated and abs(stated.adjusted()) > _MAX_EXPONENT):
        return None
    return _Numeric(abs(Fraction(stated)), percent)


class _Word(NamedTuple):
    text: str  # lowercased
    start: int
    end: int


def _integer_phrase(words: list[_Word], i: int, text: str) -> tuple[int, int]:
    """(index after, value) of the number-word phrase starting at words[i]
    ("seven", "twenty-five", "one hundred and five"); index i when none."""
    total = current = 0
    j = i
    last = ""  # "unit" | "tens" | "scale"
    while j < len(words):
        w = words[j].text
        if j > i and not _WORD_GAP.fullmatch(text[words[j - 1].end : words[j].start]):
            break
        if w == "and" and last == "scale" and j + 1 < len(words):
            nxt = words[j + 1].text
            if nxt in nw.UNITS or nxt in nw.TENS:
                j += 1
                continue
            break
        if w in nw.UNITS and last in ("", "tens", "scale"):
            if last == "tens" and nw.UNITS[w] >= nw.TEN:
                break
            current += nw.UNITS[w]
            last = "unit"
        elif w in nw.TENS and last in ("", "scale"):
            current += nw.TENS[w]
            last = "tens"
        elif w in nw.SCALES and last in ("unit", "tens"):
            scale = nw.SCALES[w]
            if scale == nw.HUNDRED:
                current *= nw.HUNDRED
            else:
                total += current * scale
                current = 0
            last = "scale"
        else:
            break
        j += 1
    return j, total + current


def _number_word_values(text: str) -> list[tuple[Fraction, int, int]]:
    """Every number written in words in `text`, with its span: integers,
    fractions ("one half", "a quarter", "three quarters", a bare "half") and
    percentages ("fifty percent" is 0.5; its integer 50 counts too)."""
    words = [_Word(m.group().lower(), m.start(), m.end()) for m in _WORD.finditer(text)]
    out: list[tuple[Fraction, int, int]] = []

    def next_is(k: int, table) -> bool:
        """words[k] exists, is in `table`, and only a word gap parts it from words[k-1]."""
        return (
            k < len(words)
            and words[k].text in table
            and bool(_WORD_GAP.fullmatch(text[words[k - 1].end : words[k].start]))
        )

    i = 0
    while i < len(words):
        word = words[i]
        j, value = _integer_phrase(words, i, text)
        if j == i:
            if word.text in ("a", "an") and next_is(i + 1, nw.DENOMINATORS):
                denominator = words[i + 1]
                out.append(
                    (Fraction(1, nw.DENOMINATORS[denominator.text]), word.start, denominator.end)
                )
                i += 1
            elif word.text in nw.HALF_WORDS:
                out.append((Fraction(1, nw.DENOMINATORS[word.text]), word.start, word.end))
            i += 1
            continue
        if next_is(j, nw.DENOMINATORS):
            denominator = words[j]
            out.append(
                (Fraction(value, nw.DENOMINATORS[denominator.text]), word.start, denominator.end)
            )
            i = j + 1
            continue
        out.append((Fraction(value), word.start, words[j - 1].end))
        if next_is(j, nw.PERCENT_WORDS):
            out.append((Fraction(value, nw.PERCENT), word.start, words[j].end))
        i = j
    return out


def _number_word_hits(
    text: str, numeric: _Numeric | None, values: list[tuple[Fraction, int, int]] | None = None
) -> list[tuple[int, int]]:
    """Strict mode: the spans where `text` writes the numeric answer's value in
    words (`values`: `_number_word_values(text)`, when the caller has it)."""
    if numeric is None:
        return []
    if values is None:
        values = _number_word_values(text)
    return [(a, b) for value, a, b in values if value == numeric.value]


def _too_long(token: AnswerToken) -> bool:
    return token.number and len(token.value) > _MAX_VALUE_DIGITS


def _mixed_values(text: str, toks: list[AnswerToken]) -> list[tuple[Fraction, int, int]]:
    """Every mixed number "W N/D" in `text` with its value and span (KaTeX
    shows "2\\tfrac{1}{2}" as 2½, which tex_plain writes "2 1/2"): whole
    numbers within the bounds, a proper fraction, only whitespace between the
    whole part and the fraction, and no "^" or "/" on either side."""
    out = []
    for i in range(len(toks) - 3):
        whole, top, slash, bottom = toks[i : i + 4]
        if slash.value != "/" or not all(
            t.number and t.value.isdigit() and not _too_long(t) for t in (whole, top, bottom)
        ):
            continue
        if not text[whole.end : top.start].isspace():
            continue
        if (i and toks[i - 1].value in ("^", "/")) or (i + 4 < len(toks) and toks[i + 4].value in ("^", "/")):
            continue
        numerator, denominator = int(top.value), int(bottom.value)
        if 0 < numerator < denominator:
            out.append((int(whole.value) + Fraction(numerator, denominator), whole.start, bottom.end))
    return out


def _mixed_hits(
    text: str, toks: list[AnswerToken], target: Fraction | None, memo: dict | None = None
) -> list[tuple[int, int]]:
    """The rendered views: the spans where `text` writes `target` as a mixed
    number (`memo`: a prepared text's cache of its values)."""
    if target is None:
        return []
    values = _memoised(memo, "mixed", lambda: _mixed_values(text, toks))
    return [(a, b) for value, a, b in values if value == target]


def _memoised(memo: dict | None, key, build):
    """`build()`, kept in `memo` (a prepared text's cache) when there is one."""
    if memo is None:
        return build()
    if key not in memo:
        memo[key] = build()
    return memo[key]


def _written_values(text: str, toks: list[AnswerToken], bounded: bool) -> list[tuple[Fraction, int, int]]:
    """Strict mode: every value `text` writes as a LaTeX fraction, a
    percentage or a fraction a/b, with its span. `bounded` (the rendered
    views): a number past _MAX_VALUE_DIGITS digits keeps its place but is read
    as no number."""
    if bounded:
        toks = [t._replace(value="#", number=False) if _too_long(t) else t for t in toks]
    out = []
    for m in _LATEX_FRACTION.finditer(text):
        denominator = Fraction(m.group("den"))
        if denominator:
            out.append((Fraction(m.group("num")) / denominator, *m.span()))
    for t, nxt in zip(toks, toks[1:], strict=False):
        if t.number and nxt.value in ("%", "percent"):
            out.append((Fraction(t.value) / nw.PERCENT, t.start, nxt.end))
    rest = toks[1:]
    for t, slash, den in zip(toks, rest, rest[1:], strict=False):
        if t.number and slash.value == "/" and den.number and Fraction(den.value):
            out.append((Fraction(t.value) / Fraction(den.value), t.start, den.end))
    return out


def _number_values(toks: list[AnswerToken], bounded: bool) -> list[tuple[Fraction, int, int]]:
    """Every number of `toks` with its value (a percentage answer's plain form)."""
    return [
        (Fraction(t.value), t.start, t.end) for t in toks if t.number and not (bounded and _too_long(t))
    ]


def _numeric_hits(
    text: str,
    toks: list[AnswerToken],
    numeric: _Numeric | None,
    *,
    words: bool = True,
    bounded: bool = False,
    memo: dict | None = None,
) -> list[tuple[int, int]]:
    """Strict mode: the spans where `text` writes the numeric answer's value
    as a number word (unless `words` is False), a LaTeX fraction, a percentage
    or a fraction a/b. `bounded`: see `_written_values`. `memo`: a prepared
    text's cache of the values it writes, shared by every item."""
    if numeric is None:
        return []
    target = numeric.value
    hits = _number_word_hits(text, numeric) if words else []
    written = _memoised(memo, ("written", bounded), lambda: _written_values(text, toks, bounded))
    hits += [(a, b) for value, a, b in written if value == target]
    if numeric.percent:
        numbers = _memoised(memo, ("numbers", bounded), lambda: _number_values(toks, bounded))
        hits += [(a, b) for value, a, b in numbers if value * nw.PERCENT == target]
    return hits


class _Rules(NamedTuple):
    """Everything ONE VIEW of a detect_leak / leak_spans call checks, built once per call."""

    grams: set[tuple[str, ...]]
    n: int
    answer: _Answer
    option: _OptionRule | None
    strict: bool
    option_run: tuple[str, ...]  # strict: the correct option's text as answer tokens
    numeric: _Numeric | None  # strict: the numeric answer's value
    # The rendered views (A173): numbers are read within bounds, and a mixed
    # number "2 1/2" states this value (None: the raw view, or no number).
    mixed: Fraction | None = None
    bounded: bool = False


def _view_rules(
    reference: str,
    final_answer: str,
    canonical_answer: str | None,
    correct_option: str | None,
    strict: bool,
    option_text: str | None,
    *,
    rendered: bool = False,
) -> _Rules:
    answer = _answer(final_answer, canonical_answer)
    option = _option_rule(correct_option)
    n, grams = _reference_grams(reference)
    option_run = answer_run(option_text) if strict and option_text else ()
    numeric = _numeric(final_answer, answer, bounded=rendered) if strict else None
    rules = _Rules(grams, n, answer, option, strict, option_run, numeric)
    if not rendered:
        return rules
    return rules._replace(mixed=_mixed_target(answer, numeric), bounded=True)


def _mixed_target(answer: _Answer, numeric: _Numeric | None) -> Fraction | None:
    """The value a mixed number must have to state the answer (the rendered
    views): the strict numeric value, else the canonical magnitude."""
    if numeric is not None:
        return numeric.value
    magnitude = answer.magnitude
    if magnitude is None or (magnitude and abs(magnitude.adjusted()) > _MAX_EXPONENT):
        return None
    return Fraction(magnitude)


# ── the views (spec §13 A173; module docstring, VIEWS) ──────────────────────


def _seen(text: str) -> str:
    """`text` as the student sees it rendered (learning.leak_views.seen)."""
    return seen(text)


class _ItemRules:
    """One item's rules for every view, built once per call (or per turn)."""

    __slots__ = ("raw", "tex", "plain", "keep", "_inputs", "_math")

    def __init__(
        self, raw: _Rules, tex: _Rules | None, plain: bool, keep: frozenset[str], inputs: tuple
    ) -> None:
        self.raw = raw  # built from the reference, final answer and option text as written
        # Built from the same three as rendered; None when the rendered final
        # answer has no answer token (that view then finds nothing — never a
        # new ValueError).
        self.tex = tex
        # None of the three holds TeX or an ASCII spelling the fold rewrites:
        # `tex` reads them as `raw` does (with the rendered views' number
        # bounds), so on a text that is its own rendering it is not read.
        self.plain = plain
        # The detectors whose raw hits are never dismissed (DISMISSALS (c)):
        # their key renders to no token, so its plain reading is all there is.
        self.keep = keep
        self._inputs = inputs
        self._math: _Rules | None | bool = False  # built on first use

    @property
    def math(self) -> _Rules | None:
        """The math view's rules (built on first use; None when its final
        answer reads to no token). No option-letter rule: letters stand apart
        in a math span, so every letter of a formula would be a standalone one."""
        if self._math is False:
            reference, final_answer, canonical_answer, strict, option = self._inputs
            try:
                self._math = _view_rules(
                    math_seen(reference),
                    math_key(final_answer),
                    canonical_answer,
                    None,
                    strict,
                    math_key(option) if option else None,
                    rendered=True,
                )
            except ValueError:
                self._math = None
        return self._math  # type: ignore[return-value]


def _rules(
    reference: str,
    final_answer: str,
    canonical_answer: str | None,
    correct_option: str | None,
    strict: bool,
    option_text: str | None,
) -> _ItemRules:
    raw = _view_rules(reference, final_answer, canonical_answer, correct_option, strict, option_text)
    option = option_text if strict and option_text else None  # read in strict mode only
    inputs = (reference, final_answer, canonical_answer, strict, option)
    if not (differs(reference) or differs(final_answer) or differs(option)):
        tex = raw._replace(mixed=_mixed_target(raw.answer, raw.numeric), bounded=True)
        return _ItemRules(raw, tex, True, frozenset(), inputs)
    try:
        tex = _view_rules(
            _seen(reference),
            _seen(final_answer),
            canonical_answer,
            correct_option,
            strict,
            _seen(option) if option else None,
            rendered=True,
        )
    except ValueError:
        tex = None
    keep = set()
    if tex is None:
        keep.add("final_answer")
    if not tokens(_seen(reference)):
        keep.add("ngram")
    if option and not answer_run(_seen(option)):
        keep.add("option")
    return _ItemRules(raw, tex, False, frozenset(keep), inputs)


def _kept(
    hits: list[tuple[int, int, Detector]],
    text: str,
    markup: tuple[tuple[int, int], ...],
    cover: tuple[tuple[int, int], ...],
    keep: frozenset[str],
) -> list[tuple[int, int, Detector]]:
    """The raw view's hits the rendering does not contradict (DISMISSALS):
    (a) none of its tokens lies in markup, (b) it is not wholly inside a
    rendered copy of `given` — except a hit of a detector in `keep` (c)."""
    if not markup and not cover:
        return hits
    return [
        h
        for h in hits
        if h[2] in keep or not (in_markup(text, h[0], h[1], markup) or covered(h[0], h[1], cover))
    ]


def _same_lemma(token: str, answer: str) -> bool:
    """Strict mode (PKG-07 review round 3, C1(c)): `token` states the answer
    token `answer` — equal, or, both alphabetic, one lemma: a shared stem of at
    least LEAK_STEM_MIN_CHARS characters covering at least LEAK_STEM_MIN_SHARE
    of the longer word ("mitochondria"/"mitochondrion", "returns"/"return";
    never "less"/"lesson"). A structural bound on the endings, never a word list;
    numbers and symbols are compared exactly (by value, as answer tokens are)."""
    if token == answer:
        return True
    if not (token.isalpha() and answer.isalpha()):
        return False
    stem = len(os.path.commonprefix((token, answer)))
    longer = max(len(token), len(answer))
    return stem >= max(params.LEAK_STEM_MIN_CHARS, math.ceil(params.LEAK_STEM_MIN_SHARE * longer))


def _lemma_index(toks: list[AnswerToken]) -> dict[str, list[int]]:
    """Where each token value starts ("=" + value) and, for an alphabetic token
    of at least LEAK_STEM_MIN_CHARS, its stem prefix ("~" + the first
    LEAK_STEM_MIN_CHARS characters) — the only places `_same_lemma` can match:
    a non-equal match needs a shared prefix of at least LEAK_STEM_MIN_CHARS
    between two alphabetic words (PKG-14, spec §13 A101: an exact index, not a
    heuristic; `_lemma_run_hits` finds the same spans with or without it)."""
    stem = params.LEAK_STEM_MIN_CHARS
    index: dict[str, list[int]] = {}
    for i, t in enumerate(toks):
        index.setdefault("=" + t.value, []).append(i)
        if t.value.isalpha() and len(t.value) >= stem:
            index.setdefault("~" + t.value[:stem], []).append(i)
    return index


def _lemma_starts(index: dict[str, list[int]], first: str) -> list[int]:
    stem = params.LEAK_STEM_MIN_CHARS
    starts = set(index.get("=" + first, ()))
    if first.isalpha() and len(first) >= stem:
        starts.update(index.get("~" + first[:stem], ()))
    return sorted(starts)


def _lemma_run_hits(
    toks: list[AnswerToken], run: tuple[str, ...], index: dict[str, list[int]] | None = None
) -> list[tuple[int, int]]:
    """The spans where `toks` hold `run` token by token up to inflection
    (`_same_lemma`). `index`: `_lemma_index(toks)`, when the caller has it —
    only the positions where run[0] can match are tried."""
    k = len(run)
    if not k:
        return []
    last = len(toks) - k
    starts = range(last + 1) if index is None else [i for i in _lemma_starts(index, run[0]) if i <= last]
    return [
        (toks[i].start, toks[i + k - 1].end)
        for i in starts
        if all(_same_lemma(toks[i + j].value, run[j]) for j in range(k))
    ]


def _final_hits(text: str, toks: list[AnswerToken], rules: _Rules) -> list[tuple[int, int]]:
    hits = _answer_hits(toks, rules.answer) + _mixed_hits(text, toks, rules.mixed)
    if rules.strict:
        hits += _numeric_hits(text, toks, rules.numeric, bounded=rules.bounded)
        hits += _lemma_run_hits(toks, rules.answer.run)
    return hits


def _option_text_hits(
    toks: list[AnswerToken], rules: _Rules, index: dict[str, list[int]] | None = None
) -> list[tuple[int, int]]:
    # option_run is set in strict mode only, so its inflections count too
    return _lemma_run_hits(toks, rules.option_run, index)


def _ngrams(seq: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(seq[i : i + n]) for i in range(len(seq) - n + 1)} if n > 0 else set()


def _reference_grams(reference: str) -> tuple[int, set[tuple[str, ...]]]:
    """(n, the reference's n-grams) with n = LEAK_NGRAM; a shorter reference is
    one gram, its whole token run (else a short reference could never leak)."""
    ref = tokens(reference)
    n = min(params.LEAK_NGRAM, len(ref))
    return n, _ngrams(ref, n)


# ── served mode (PKG-07 fix round 2, N1/n2) ─────────────────────────────────

# Answer position, read on the text before a hit: an answer/result/equals
# construction or an option keyword (a copula allowed after it), a bare copula,
# or "=", ":" or an arrow — then separators and opening markup, then the hit.
_ANSWER_LEAD = re.compile(
    rf"(?:(?i:{_NOT_ALNUM_BEFORE}(?:answers?|results?|equals?|{_WEAK_KEYWORDS}|{_STRONG_KEYWORDS})"
    rf"(?:{_COPULA})?)|(?i:{_COPULA})|[=:]|{_ARROW}){_SEPARATORS}{_OPENING}$"
)
# Or the hit is a clause on its own: a clause start before it (the text's
# start or clause punctuation), a clause break after it.
_CLAUSE_OPEN = re.compile(rf"(?:^|[.;:!?\n—–])\s{{0,4}}{_OPENING}$")
_CLAUSE_CLOSE = re.compile(rf"{_CLOSING}{_CLAUSE_BREAK}")
# Or the text names the hit the answer right after it: "<hit> as the (final)
# answer", "<hit> as your result" (PKG-10 fix round 4, spec §13 A77) — the same
# answer/result keywords as _ANSWER_LEAD, read after the hit.
_ANSWER_AFTER = re.compile(
    rf"{_CLOSING}\s+(?i:as)\s+(?:[\w'-]+\s+){{0,3}}?(?i:answers?|results?)\b"
)
_POSITION_WINDOW = params.LEAK_POSITION_WINDOW_CHARS


def _answer_position(text: str, start: int, end: int) -> bool:
    """The hit at text[start:end] is where an answer goes (served mode)."""
    before = text[max(0, start - _POSITION_WINDOW) : start]
    if _ANSWER_LEAD.search(before) or _ANSWER_AFTER.match(text, end):
        return True
    clause_start = (
        _CLAUSE_OPEN.search(before)
        if start > _POSITION_WINDOW
        else re.search(rf"(?:(?<![\s\S])|[.;:!?\n—–])\s{{0,4}}{_OPENING}$", before)
    )
    return bool(clause_start and _CLAUSE_CLOSE.match(text, end))


_NEXT_WORD = re.compile(r"[\s\-]{1,4}([A-Za-z]{3,})")


def _quantifies_given(text: str, end: int, given_words: set[str]) -> bool:
    """A number word right before a word the given text holds — the item's own
    object ("two nonzero terms" for "how many nonzero terms …") — states the
    count the item asks for (final round)."""
    m = _NEXT_WORD.match(text, end)
    return bool(m and m.group(1).lower() in given_words)


def confront_text_states_answer(
    text: str,
    *,
    final_answer: str,
    canonical_answer: str | None = None,
    correct_option: str | None = None,
    option_text: str | None = None,
) -> bool:
    """PKG-10 fix round 4 (spec §13 A77): whether an item-drafted wrong-reason
    text states the answer — the ONE decision behind both the drafting lint
    (checks._wrong_text_answer_reasons refuses such a draft) and the
    confrontation line (routes' _LoopTurn._confront_line withholds it while the
    answer is unreleased), so what is stored is exactly what can be served.

    detect_leak's strict final-answer and option rules with no reference and no
    provenance of any kind: the answer anywhere, number words, fractions and
    other notations included, and the correct option's letter / text — fail
    closed. Round 4's "the <value the prompt shows>" exemption was removed in
    round 5 (R5-1): the same shape primes the answer ("Treats the 2 as the
    final value."), so such a reason is re-drafted. The reference's n-grams are not read:
    a wrong reason shares the concept's vocabulary with the reference ("the
    derivative of the inner function") without stating the answer, and the
    tutor reply the line primes is leak-checked on its own."""
    rules = _rules("", final_answer, canonical_answer, correct_option, True, option_text)
    views = _views(text)
    raw = _states_hits(text, rules.raw)
    if _kept(raw, text, _markup(views), (), rules.keep):
        return True
    return any(_states_hits(*view) for view in _other_views(text, views, rules))


def _states_hits(text: str, rules: _Rules) -> list[tuple[int, int, Detector]]:
    """One view of `confront_text_states_answer`: the strict option and final-answer rules' hits."""
    toks = answer_tokens(text)
    option = _option_hits(text, rules.option, strict=True) + _option_text_hits(toks, rules)
    return [(a, b, "option") for a, b in option] + [
        (a, b, "final_answer") for a, b in _final_hits(text, toks, rules)
    ]


def _given_grams(given: str) -> set[tuple[str, ...]]:
    """The LEAK_PROVENANCE_MIN_TOKENS-grams of `given`'s answer tokens."""
    n = params.LEAK_PROVENANCE_MIN_TOKENS
    theirs = [t.value for t in answer_tokens(given)]
    return {tuple(theirs[i : i + n]) for i in range(len(theirs) - n + 1)}


def _copied_runs(
    text: str, given: str, *, toks: list[AnswerToken] | None = None, grams=None
) -> list[tuple[int, int]]:
    """The spans of `text` it copied verbatim from `given`: unions of runs of
    LEAK_PROVENANCE_MIN_TOKENS consecutive answer tokens that `given` also
    holds consecutively (numbers compared by value). `toks` / `grams`: the
    text's answer tokens and `_given_grams(given)`, when the caller has them."""
    n = params.LEAK_PROVENANCE_MIN_TOKENS
    toks = answer_tokens(text) if toks is None else toks
    grams = _given_grams(given) if grams is None else grams
    values = [t.value for t in toks]
    runs: list[tuple[int, int]] = []
    for i in range(len(toks) - n + 1):
        if tuple(values[i : i + n]) in grams:
            a, b = toks[i].start, toks[i + n - 1].end
            if runs and a <= runs[-1][1]:
                runs[-1] = (runs[-1][0], max(runs[-1][1], b))
            else:
                runs.append((a, b))
    return runs


def _inside_copy(span: tuple[int, int], runs: list[tuple[int, int]]) -> bool:
    """The hit lies inside a copied run that reaches past it. `runs` are
    sorted and apart (`_copied_runs` joins overlapping ones), so only the last
    run starting at or before the hit can hold it (a bisect, not a scan: a
    long text of copies has as many runs as hits)."""
    a, b = span
    k = bisect_right(runs, (a, math.inf)) - 1
    if k < 0:
        return False
    ra, rb = runs[k]
    return ra <= a and b <= rb and (ra < a or b < rb)


class GivenText(NamedTuple):
    """What served mode reads off the text the model was GIVEN (`given`),
    computed once and shared by every scan of a turn (PKG-14, spec §13 A101)."""

    grams: set[tuple[str, ...]]  # `_given_grams(given)`: the provenance rule
    words: set[str]  # its 3+-letter words: `_quantifies_given`
    # The same two read off `given` as rendered — what the rendered view's
    # provenance is judged against; None when `given` is its own rendering
    # (no TeX, no ASCII spelling the fold rewrites: that view reads the fields above).
    tex: GivenText | None = None
    # The math view's provenance (A173): the grams of `given` read in the math
    # view — its spans as math — and of the whole of it read as math (a plain
    # prompt's "PV = nRT" is "P V =n R T" there). None: not built.
    math: GivenText | None = None
    holds_tex: bool = False  # `given` holds TeX: the rendered copies dismiss raw hits


def _given_view(given: str) -> GivenText:
    return GivenText(_given_grams(given), {w.lower() for w in re.findall(r"[A-Za-z]{3,}", given)})


def given_text(given: str) -> GivenText:
    raw = _given_view(given)
    tex = _given_view(_seen(given)) if differs(given) else None
    rendered = _seen(given) if tex is not None else given
    as_math = math_seen(given) if has_math(given) else rendered
    grams = _given_grams(as_math) | _given_grams(read_as_math(rendered))
    math = GivenText(grams, (tex or raw).words)
    return raw._replace(tex=tex, math=math, holds_tex=has_tex(given))


class ServedText(NamedTuple):
    """Everything served mode reads off the EMITTED text that does not depend on
    the item — computed once per scanned text and shared by every item's rules
    (PKG-14, spec §13 A101: a scan of N items tokenised the text N times)."""

    text: str
    ascii_spans: list[tuple[int, int]]
    words: list[str]
    toks: list[AnswerToken]
    runs: list[tuple[int, int]]  # spans copied from `given` (provenance)
    number_words: list[tuple[Fraction, int, int]]
    folded: tuple[str, list[int]]
    given_words: set[str]
    lemma_index: dict[str, list[int]]
    ngram_sets: dict[int, set[tuple[str, ...]]]  # n → the text's n-grams (filled on use)
    memo: dict  # the numbers the text writes, by kind (filled on use; `_memoised`)
    # The rendered view (spec §13 A173): the same reading of the text as
    # rendered, against `given` as rendered. None when it is this view over
    # again (the text and `given` are their own renderings).
    tex: ServedText | None = None
    # On a rendered view of a text that held TeX: per character of `text`, its
    # span in the SOURCE the hits are reported in (learning.tex_plain).
    origin: list[tuple[int, int]] | None = None
    # The math view (A173): the text's math spans read as math, against
    # `given` read as math. None when the text opens no math span.
    math: ServedText | None = None
    # The dismissals of the raw view's hits (DISMISSALS): the markup of the
    # text, and the source its rendered copies of `given` cover.
    markup: tuple[tuple[int, int], ...] = ()
    cover: tuple[tuple[int, int], ...] = ()


def _view_text(text: str, given: GivenText) -> ServedText:
    """One view of a served text, prepared against one view of `given`."""
    ascii_spans = [(m.start(), m.end()) for m in _TOKEN.finditer(text)]
    toks = answer_tokens(text)
    return ServedText(
        text=text,
        ascii_spans=ascii_spans,
        words=[text[a:b].lower() for a, b in ascii_spans],
        toks=toks,
        runs=_copied_runs(text, "", toks=toks, grams=given.grams),
        number_words=_number_word_values(text),
        folded=_option_folded(text),
        given_words=given.words,
        lemma_index=_lemma_index(toks),
        ngram_sets={},
        memo={},
    )


def served_text(text: str, given: GivenText | str, *, views: TextViews | None = None) -> ServedText:
    """`text` prepared for served mode, every view. `views`: the text's
    renderings (`leak_views.text_views(text)`), when the caller has them — the
    served scan passes the window of a longer text's renderings; else they are
    read here when the text needs them."""
    if isinstance(given, str):
        given = given_text(given)
    raw = _view_text(text, given)
    if views is None:
        views = _views(text)
    if views.seen is not None:
        tex = _view_text(views.seen.text, given.tex or given)._replace(origin=views.seen.spans)
    elif given.tex is not None:  # the same text, judged against `given` as rendered
        runs = _copied_runs(text, "", toks=raw.toks, grams=given.tex.grams)
        tex = raw._replace(runs=runs, given_words=given.tex.words)
    else:
        tex = None
    math = None
    if views.math is not None:
        math = _view_text(views.math.text, given.math or given)._replace(origin=views.math.spans)
    # (b) on a text or a `given` that holds TeX: the source the rendered copies cover
    cover = coverage(tex.runs, tex.origin) if tex is not None and (views.tex or given.holds_tex) else ()
    return raw._replace(tex=tex, math=math, markup=_markup(views), cover=cover)


def _rendered_view(st: ServedText, rules: _ItemRules) -> tuple[ServedText, _Rules] | None:
    """The rendered view of a served check: (the prepared text as rendered,
    that view's rules). None when it is the raw view over again (the text,
    `given` and the rules' inputs are their own renderings) or finds nothing
    (`rules.tex`)."""
    if rules.tex is None:
        return None
    if st.tex is not None:
        return st.tex, rules.tex
    return None if rules.plain else (st, rules.tex)


def _mapped(hits: list[tuple[int, int, Detector]], view: ServedText) -> list[tuple[int, int, Detector]]:
    """A rendered view's hits, their spans mapped back to the SOURCE."""
    origin = view.origin
    if origin is None:
        return hits
    return [(origin[a][0], origin[b - 1][1], d) for a, b, d in hits if b > a]


def _rendered_hits(st: ServedText, rules: _ItemRules) -> list[tuple[int, int, Detector]]:
    """The rendered view's served-mode hits, their spans in the SOURCE."""
    view = _rendered_view(st, rules)
    return [] if view is None else _mapped(_view_hits(*view), view[0])


def _math_hits(st: ServedText, rules: _ItemRules) -> list[tuple[int, int, Detector]]:
    """The math view's served-mode hits, their spans in the SOURCE."""
    if st.math is None or rules.math is None:
        return []
    return _mapped(_view_hits(st.math, rules.math), st.math)


def _raw_hits(st: ServedText, rules: _ItemRules) -> list[tuple[int, int, Detector]]:
    """The raw view's served-mode hits the rendering does not contradict."""
    return _kept(_view_hits(st, rules.raw), st.text, st.markup, st.cover, rules.keep)


def _served_hits_on(st: ServedText, rules: _ItemRules) -> list[tuple[int, int, Detector]]:
    """`_served_hits` on a prepared text: every view's hits (the raw view's
    first), every span in the source text."""
    return _raw_hits(st, rules) + _rendered_hits(st, rules) + _math_hits(st, rules)


def _view_hits(st: ServedText, rules: _Rules) -> list[tuple[int, int, Detector]]:
    """One view's hits on its prepared text: every rule's hits in served mode,
    labelled with their detector: copies of `given` dropped, strict number words
    and standalone letters kept only in answer position."""
    text = st.text
    hits: list[tuple[int, int, Detector]] = []
    n = rules.n
    words = st.words
    if rules.grams and n > 0:
        if n not in st.ngram_sets:
            st.ngram_sets[n] = _ngrams(words, n)
        if not rules.grams.isdisjoint(st.ngram_sets[n]):  # the spans only on a hit
            hits += [
                (st.ascii_spans[i][0], st.ascii_spans[i + n - 1][1], "ngram")
                for i in range(len(words) - n + 1)
                if tuple(words[i : i + n]) in rules.grams
            ]
    toks = st.toks
    final = _answer_hits(toks, rules.answer) + _mixed_hits(text, toks, rules.mixed, st.memo)
    if rules.strict:
        final += _numeric_hits(
            text, toks, rules.numeric, words=False, bounded=rules.bounded, memo=st.memo
        )
        final += _lemma_run_hits(toks, rules.answer.run, st.lemma_index)
        final += [
            (a, b)
            for a, b in _number_word_hits(text, rules.numeric, st.number_words)
            if _answer_position(text, a, b) or _quantifies_given(text, b, st.given_words)
        ]
    hits += [(a, b, "final_answer") for a, b in final]
    option = _option_hits(
        text, rules.option, strict=rules.strict, gate=_answer_position, folded=st.folded
    )
    option += _option_text_hits(toks, rules, st.lemma_index)
    hits += [(a, b, "option") for a, b in option]
    return [h for h in hits if not _inside_copy((h[0], h[1]), st.runs)]


def _served_hits(text: str, rules: _ItemRules, given: str) -> list[tuple[int, int, Detector]]:
    """Every rule's hits in served mode (`_served_hits_on` of the prepared text)."""
    return _served_hits_on(served_text(text, given), rules)


def served_rules(
    *,
    reference: str,
    final_answer: str,
    canonical_answer: str | None = None,
    correct_option: str | None = None,
    option_text: str | None = None,
) -> _ItemRules:
    """The strict served-mode rules of one item, built once (PKG-14, spec §13
    A101) — the rules `detect_leak(strict=True, given=…)` builds per call, for
    every view.
    ValueError exactly where detect_leak raises (no final answer, a bad
    correct_option)."""
    return _rules(reference, final_answer, canonical_answer, correct_option, True, option_text)


def served_leaked(st: ServedText, rules: _ItemRules) -> bool:
    """`detect_leak(..., strict=True, given=…).leaked` below H6, on a prepared
    text and prebuilt rules: the same hits, so the same verdict (a view is
    read only when the ones before it find nothing)."""
    return bool(_raw_hits(st, rules) or _rendered_hits(st, rules) or _math_hits(st, rules))


def leak_spans(
    *,
    emitted: str,
    reference: str,
    final_answer: str,
    given: str,
    canonical_answer: str | None = None,
    correct_option: str | None = None,
    strict: bool = False,
    option_text: str | None = None,
) -> list[tuple[int, int]]:
    """Served mode: the sorted spans of `emitted` that state the item's answer
    — every rule's hits, minus copies of `given` and (strict) number words and
    standalone letters outside answer position."""
    rules = _rules(reference, final_answer, canonical_answer, correct_option, strict, option_text)
    return sorted({(a, b) for a, b, _ in _served_hits(emitted, rules, given)})


def detect_leak(
    *,
    reference: str,
    emitted: str,
    rung: Rung,
    final_answer: str,
    canonical_answer: str | None = None,
    correct_option: str | None = None,
    strict: bool = False,
    option_text: str | None = None,
    given: str | None = None,
) -> LeakVerdict:
    """Every parameter is keyword-only (A38 fix round, m6): detect_leak and
    leak_spans name `reference` and `emitted` in opposite orders, so a
    positional call could swap them silently. `reference` is the item's
    decrypted reference answer. `rung` is the rung the text is served at; at
    H6 the reference is the content (under gates.h6_allowed), so nothing is a
    leak. `final_answer` is the item's decrypted check_items.final_answer and
    `canonical_answer` its decrypted numeric canonical_answer (None for a free
    item). `correct_option` is an mc_reason item's key letter (None otherwise:
    the option rule is off). `strict` is the grader hint's mode (see the
    module docstring): any standalone key letter, `option_text` (the correct
    option's text; ignored unless strict) and a numeric answer's other
    notations leak too. `given` switches on served mode (the module docstring:
    provenance and answer position). ValueError on a missing or empty
    final_answer, or a correct_option that is not one letter, at every rung."""
    rules = _rules(reference, final_answer, canonical_answer, correct_option, strict, option_text)
    if Rung(rung) >= Rung.H6:
        return LeakVerdict(False, "none")
    if given is not None:  # served mode (module docstring)
        st = served_text(emitted, given)
        return (
            _first_detector(_raw_hits(st, rules))
            or _first_detector(_rendered_hits(st, rules))
            or _first_detector(_math_hits(st, rules))
            or _CLEAN
        )
    views = _views(emitted)
    markup = _markup(views)
    if markup:  # (a): the raw view's hits, less those in markup
        verdict = _first_detector(_kept(_hits(emitted, rules.raw), emitted, markup, (), rules.keep))
    else:
        verdict = _view_verdict(emitted, rules.raw)
    if verdict is not None and verdict.leaked:
        return verdict
    for view in _other_views(emitted, views, rules):
        verdict = _view_verdict(*view)
        if verdict.leaked:
            return verdict
    return _CLEAN


_CLEAN = LeakVerdict(False, "none")
_NO_VIEWS = TextViews(None, None, False)


def _views(text: str) -> TextViews:
    """The renderings of an emitted text (none for a text that is its own)."""
    return text_views(text) if differs(text) else _NO_VIEWS


def _markup(views: TextViews) -> tuple[tuple[int, int], ...]:
    return views.seen.markup if views.seen is not None else ()


def _other_views(text: str, views: TextViews, rules: _ItemRules):
    """Outside served mode: (text, rules) of the rendered view, then of the
    math view — each only where it can find what the views before it cannot.
    A generator: the math view's rules are built only when it is reached."""
    if rules.tex is not None:
        if views.seen is not None:
            yield views.seen.text, rules.tex
        elif not rules.plain:
            yield text, rules.tex
    if views.math is not None and rules.math is not None:
        yield views.math.text, rules.math


def _first_detector(hits: list[tuple[int, int, Detector]]) -> LeakVerdict | None:
    """The verdict of one view's hits, by the rules' precedence; None for no hit."""
    found = {d for _, _, d in hits}
    for detector in ("ngram", "final_answer", "option"):
        if detector in found:
            return LeakVerdict(True, detector)
    return None


def _hits(text: str, rules: _Rules) -> list[tuple[int, int, Detector]]:
    """One view's hits outside served mode, with their spans (what
    `_view_verdict` decides on, for the dismissals)."""
    hits: list[tuple[int, int, Detector]] = []
    if rules.grams and rules.n > 0:
        spans = [m.span() for m in _TOKEN.finditer(text)]
        words = [text[a:b].lower() for a, b in spans]
        n = rules.n
        hits += [
            (spans[i][0], spans[i + n - 1][1], "ngram")
            for i in range(len(words) - n + 1)
            if tuple(words[i : i + n]) in rules.grams
        ]
    toks = answer_tokens(text)
    hits += [(a, b, "final_answer") for a, b in _final_hits(text, toks, rules)]
    option = _option_hits(text, rules.option, strict=rules.strict) + _option_text_hits(toks, rules)
    return hits + [(a, b, "option") for a, b in option]


def _view_verdict(emitted: str, rules: _Rules) -> LeakVerdict:
    """One view of a check outside served mode, the rules in their precedence."""
    if rules.grams & _ngrams(tokens(emitted), rules.n):
        return LeakVerdict(True, "ngram")
    toks = answer_tokens(emitted)
    if _final_hits(emitted, toks, rules):
        return LeakVerdict(True, "final_answer")
    if _option_hits(emitted, rules.option, strict=rules.strict) or _option_text_hits(toks, rules):
        return LeakVerdict(True, "option")
    return LeakVerdict(False, "none")
