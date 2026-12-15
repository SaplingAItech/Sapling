"""learning/tex_plain.py (spec §13 A173, issue #920): LaTeX read as the plain
math a student sees rendered — the rewrite the answer-leak detector judges
beside the source.

Pinned here: every rule of the module docstring, the contract of `Detexed`
(spans per character, monotone, inside the source, one span per rewritten
unit), identity when `has_tex` is False, and that no str makes it raise or
run long (unbalanced braces, a lone backslash, a half-streamed macro, control
characters, deep nesting, huge inputs).
"""

from __future__ import annotations

import ast
import random
import time
from pathlib import Path

import pytest

from learning import tex_plain
from learning.checks import answer_run
from learning.tex_plain import Detexed, detex, has_tex, plain


@pytest.mark.parametrize(
    "source, expected",
    [
        # math delimiters are dropped; \$ is a literal dollar
        (r"$x$", "x"),
        (r"$$x$$", "x"),
        (r"\(x\)", "x"),
        (r"\[x\]", "x"),
        (r"It costs \$5.", "It costs $5."),
        # a control word swallows the whitespace after it
        (r"2\pi r", "2πr"),
        ("2\\pi\n r", "2πr"),
        (r"$2\pi r$", "2πr"),
        # fractions: a simple group bare, anything else in parentheses
        (r"\frac{1}{2}", "1/2"),
        (r"\dfrac{1}{2}", "1/2"),
        (r"\tfrac{1}{2}", "1/2"),
        (r"\cfrac{1}{2}", "1/2"),
        (r"\frac{x+1}{2}", "(x+1)/2"),
        (r"\frac{0.5}{2x}", "0.5/2x"),
        (r"\frac12", "1/2"),
        (r"\frac ab", "a/b"),
        (r"\frac{\pi}{2}", "π/2"),
        (r"\frac\pi2", "π/2"),
        (r"\frac{\frac{1}{2}}{\sqrt{3}}", "(1/2)/(√3)"),
        (r"\frac {1} {2}", "1/2"),
        (r"\binom{n}{k}", "(n choose k)"),
        (r"{1 \over 2}", "1 /2"),
        (r"{n \choose k}", "n  choose k"),
        # scripts: bare when simple, else ^(…)
        (r"x^{2}", "x^2"),
        (r"x^2", "x^2"),
        (r"x^{n-1}", "x^(n-1)"),
        (r"10^{-3}", "10^(-3)"),
        (r"a_{1}", "a_1"),
        (r"a_{n+1}", "a_(n+1)"),
        (r"e^{-x^{2}}", "e^(-x^2)"),
        (r"x^{}", "x"),
        (r"90^\circ", "90°"),
        (r"90^{\circ}", "90°"),
        (r"f^{\prime}(x)", "f'(x)"),
        (r"f^\prime(x)", "f'(x)"),
        # roots
        (r"\sqrt{2}", "√2"),
        (r"\sqrt 2", "√2"),
        (r"\sqrt{x+1}", "√(x+1)"),
        (r"\sqrt[3]{x}", "∛x"),
        (r"\sqrt[4]{x+1}", "∜(x+1)"),
        (r"\sqrt[n]{x}", "(n)√x"),
        # operators → the symbols the A34 tokenizer has
        (r"6 \cdot x", "6 *x"),
        (r"6 \times x", "6 *x"),
        (r"6 \ast x", "6 *x"),
        (r"6 \div 2", "6 ÷2"),
        (r"\pm 2", "±2"),
        (r"x \le 2, x \leq 2, x \ge 2, x \geq 2", "x ≤2, x ≤2, x ≥2, x ≥2"),
        (r"x \ne 2, x \neq 2, x \approx 2", "x ≠2, x ≠2, x ≈2"),
        (r"x \to 0, x \rightarrow 0", "x →0, x →0"),
        (r"p \Rightarrow q, p \implies q", "p ⇒q, p ⇒q"),
        (r"\infty, \sum, \prod, \int, \partial", "∞, ∑, ∏, ∫, ∂"),
        (r"x \not= 3", "x ≠ 3"),
        (r"x \not\in S", "x ∈S"),
        # Greek letters, variants as the plain letter
        (r"\alpha\beta\gamma \Delta \Omega", "αβγΔΩ"),
        (r"\epsilon \varepsilon \phi \varphi", "εεφφ"),
        # escaped characters are the character
        (r"50\%, \{a\}, a\_b, R\&D, \#1", "50%, {a}, a_b, R&D, #1"),
        (r"\|x\|", "|x|"),
        # spacing
        (r"a\,b\;c\:d\ e\quad f\qquad g", "a b c d e f g"),
        (r"a\!b", "ab"),
        (r"a \\ b", "a   b"),
        # sizing / style with no visible text
        (r"\left(x-3\right)^2", "(x-3)^2"),
        (r"\big(x\big)", "(x)"),
        (r"\Bigl[ x \Bigr]", "[ x ]"),
        (r"\displaystyle x", "x"),
        (r"\textstyle x", "x"),
        (r"\sum\limits_{i} x \nolimits", "∑_i x "),
        (r"\left. y \right|_{0}", " y |_0"),
        (r"\left\{ x \right\}", "{ x }"),
        # wrappers reduced to their contents
        (r"\text{m/s}", "m/s"),
        (r"\textbf{bold} \textit{it} \texttt{tt}", "bold it tt"),
        (r"\mathrm{m} \mathbf{v} \mathit{x} \mathsf{s} \mathtt{t}", "m v x s t"),
        (r"\mathbb{R} \mathcal{L}", "R L"),
        (r"\operatorname{lcm}(a,b)", " lcm(a,b)"),
        (r"\boxed{42}", "42"),
        (r"\underline{x} \overline{AB}", "x AB"),
        (r"\hat{x} \bar{x} \vec{v} \tilde{x}", "x x v x"),
        (r"\vec v", "v"),
        (r"9.8\,\mathrm{m/s^2}", "9.8 m/s^2"),
        (r"9.8\,\text{m/s}^2", "9.8 m/s^2"),
        # environments
        (r"\begin{aligned} a &= b \\ c &= d \end{aligned}", "  a  = b   c  = d  "),
        (r"\begin{array}{cc} 1 & 2 \end{array}", "  1   2  "),
        ("Q&A", "Q&A"),
        (r"R&D \alpha", "R&D α"),
        # arguments that show no text
        (r"a\phantom{xyz}b", "a b"),
        (r"\textcolor{red}{x}", " x"),
        (r"\label{eq:1} x", "  x"),
        (r"\phantom{unclosed", " unclosed"),
        # an unknown control word keeps its name as a word
        (r"\sin x", " sin x"),
        (r"x\foo y", "x foo y"),
        (r"2\cos\theta", "2 cos θ"),
        # remaining bare braces are dropped
        (r"{a}{b}", "ab"),
        (r"{\bf x}", "x"),
    ],
)
def test_the_rewrite_rules(source, expected):
    assert plain(source) == expected
    assert has_tex(source) or source == expected


@pytest.mark.parametrize(
    "source, expected",
    [
        ("\x0crac{1}{2}", "1/2"),  # \f eaten: FORM FEED + "rac"
        ("\x0corall x", "∀x"),
        ("\x08eta", "β"),  # \b eaten: BACKSPACE + "eta"
        ("\x08oxed{4}", "4"),
        ("\x08ar{x}", "x"),
        ("\x0coo", " foo "),  # an unknown word keeps its name, the eaten letter restored
        ("3 \times 4", "3 *4"),  # \t eaten: TAB + "imes"
        ("5 \text{m}", "5 m"),
        ("x \to 0", "x →0"),
        ("\theta", "θ"),
        ("\tau", "τ"),
        ("\tfrac{1}{2}", "1/2"),
        ("\rho", "ρ"),  # \r eaten: CR + "ho"
        ("\right)", ")"),
        ("\rightarrow", "→"),
        ("x \neq 2", "x ≠2"),  # \n eaten: LF + "eq"
        ("\nu", "ν"),
        ("x \ne 2", "x ≠2"),
        ("\nabla f", "∇f"),
    ],
)
def test_json_eaten_escapes_are_read_as_the_control_word(source, expected):
    assert has_tex(source)
    assert plain(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "one\ttwo",
        "a line\nanother line",
        "windows\r\nline",
        "\tan apple",  # a function name is not in the known list
        "tab\text me",  # \text needs its brace
        "line\nuse this",  # "use" is not "u"
        "line\nnot this",
        "the\ttimes table",  # TAB + "times" is no tail of a known word
        "a\rhome",
    ],
)
def test_ordinary_control_characters_are_no_tex(source):
    assert not has_tex(source)
    assert plain(source) == source


def test_a_newline_before_a_lone_tail_is_read_as_the_control_word():
    """The known limit of the JSON rule, pinned: an eaten escape and a line
    that starts with the same letters are one string."""
    assert plain("so\nu = 3") == "soν= 3"
    assert plain("then\ne = 2.718") == "then≠= 2.718"


@pytest.mark.parametrize(
    "source, expected",
    [
        (r"\boxed{C}", "[C]"),
        (r"\fbox{C}", "[C]"),
        (r"\textbf{C}", "_C_"),
        (r"\emph{C}", "_C_"),
        (r"\textit{C}", "_C_"),
        (r"\underline{C}", "_C_"),
        (r"\boxed{ C }", "[C]"),
        (r"\boxed{\text{C}}", "[C]"),
        (r"\boxed{\textbf{C}}", "_C_"),
        (r"\textbf{Carbon}", "Carbon"),
        (r"\boxed{42}", "42"),
        (r"\mathbf{A}", "A"),  # a math font is no emphasis (a matrix)
        (r"\boldsymbol{A}", "A"),
        (r"\textbf{C", "C"),  # unclosed: the bare wrapper
        (r"\textbf C", "C"),
    ],
)
def test_marks_keep_one_emphasised_letter(source, expected):
    assert detex(source, marks=True).text == expected
    assert "_" not in plain(source) and "[" not in plain(source)


@pytest.mark.parametrize(
    "source, expected",
    [
        ("\\", "\\"),  # a lone backslash
        ("a\\", "a\\"),
        (r"\fra", " fra "),  # a half-streamed macro
        (r"\frac", "/"),
        (r"\frac{1}", "1/"),
        (r"\frac{1}{", "1/"),
        (r"\frac{1}{2", "1/2"),
        (r"\frac{1", "1/"),
        (r"\sqrt", "√"),
        (r"\sqrt[3", "√([)3"),
        (r"x^{", "x"),
        (r"x^{2", "x^2"),
        (r"\begin", " "),
        (r"\begin{ali", " "),
        (r"\text{abc", "abc"),
        ("{{{", ""),
        ("}}}", ""),
        ("}{", ""),
        ("$", ""),
        (r"\frac{1}{2}}", "1/2"),
        (r"\frac}", "/"),
        (r"$\frac$", "/"),
        ("\x00\x01\x1f", "\x00\x01\x1f"),
        ("\x0c", "\x0c"),
        ("\x08 x", "\x08 x"),
    ],
)
def test_malformed_tex_is_read_as_far_as_it_goes(source, expected):
    assert plain(source) == expected


def _check(source: str) -> Detexed:
    """The contract of one rewrite: a span per character, monotone, inside the
    source, non-empty; identity when has_tex is False."""
    out = detex(source)
    assert isinstance(out, Detexed)
    assert len(out.spans) == len(out.text)
    prev = (0, 0)
    for start, end in out.spans:
        assert 0 <= start < end <= len(source)
        assert start >= prev[0] and end >= prev[1]
        prev = (start, end)
    if not has_tex(source):
        assert out.text == source
        assert out.spans == [(i, i + 1) for i in range(len(source))]
    assert plain(source) == out.text
    marked = detex(source, marks=True)
    assert len(marked.spans) == len(marked.text)
    return out


def test_spans_follow_checks_normalised_convention():
    """An unchanged character spans itself; every character a rewritten unit
    becomes spans the whole unit, so a cut never lands inside one."""
    out = detex(r"a\frac{1}{2}b")
    assert out.text == "a1/2b"
    assert out.spans == [(0, 1), (1, 12), (1, 12), (1, 12), (12, 13)]
    out = detex(r"2\pi r")
    assert out.text == "2πr" and out.spans == [(0, 1), (1, 5), (5, 6)]  # "\pi " with its space
    out = detex(r"x^{n-1}")
    assert out.text == "x^(n-1)" and set(out.spans[1:]) == {(1, 7)}
    out = detex(r"\frac{\sqrt{2}}{2}")  # a nested construct spans the outer one
    assert set(out.spans) == {(0, 18)}
    out = detex(r"\text{ab}")  # a wrapper's contents span themselves
    assert out.text == "ab" and out.spans == [(6, 7), (7, 8)]
    out = detex("$x$")
    assert out.text == "x" and out.spans == [(1, 2)]


def test_plain_text_is_returned_as_it_is():
    for source in ("", "The derivative of 3x^2 is 6x.", "a_b ^ c & d ~ 50% (x) [y] 1/2", "2πr ≤ 6 × 10⁻³"):
        assert not has_tex(source)
        assert _check(source).text == source
    assert plain(None) == "" and plain("") == "" and not has_tex(None) and not has_tex("")
    assert detex("") == Detexed("", [])


_FRAGMENTS = [
    "\\", "$", "$$", "{", "}", "^", "_", "&", "%", "~", "#", " ", "\n", "\t", "\r", "\x0c", "\x08",
    "\\frac", "\\dfrac", "\\sqrt", "[3]", "\\text", "\\textbf", "\\boxed", "\\begin", "\\end",
    "{aligned}", "{array}", "\\left", "\\right", ".", "(", ")", "\\pi", "\\cdot", "\\times",
    "\\not", "=", "\\,", "\\!", "\\\\", "\\{", "\\}", "\\$", "\\phantom", "\\color", "\\foo",
    "\\fra", "\\circ", "\\prime", "x", "y", "2", "0.5", "10", "imes", "ho", "eq", "u", "rac",
    "eta", "the answer", "is", "é", "π", "²", "𝑥", "​", "\x00", "퟿",
]  # fmt: skip


def test_seeded_fuzz_never_raises_and_keeps_the_contract():
    rng = random.Random(920)
    for _ in range(4000):
        source = "".join(rng.choice(_FRAGMENTS) for _ in range(rng.randint(0, 24)))
        _check(source)


def test_seeded_fuzz_of_raw_characters():
    rng = random.Random(173)
    alphabet = "\\${}^_&[]()%~ \n\t\r\x0c\x08abfnrtux012.,=/+-|*"
    for _ in range(4000):
        _check("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40))))


def test_a_lone_surrogate_and_every_control_character_are_read():
    for code in [*range(0, 0x20), 0x7F, 0x85, 0x2028, 0xD800, 0xDFFF, 0xFFFF, 0x10FFFF]:
        ch = chr(code)
        for source in (ch, f"\\{ch}", f"\\frac{ch}{ch}", f"x^{{{ch}}}", f"{ch}rac{{1}}{{2}}"):
            _check(source)


@pytest.mark.parametrize(
    "source",
    [
        "{" * 50_000,
        "}" * 50_000,
        "{" * 25_000 + "}" * 25_000,
        "\\frac{" * 20_000,
        "\\frac{" * 20_000 + "}" * 20_000,
        "\\frac" * 20_000,
        "\\sqrt[" * 20_000,
        "^{" * 30_000,
        "\\textbf{" * 15_000 + "C" + "}" * 15_000,
        "\\begin{" * 20_000,
        "\\" * 100_001,
        "$" * 100_000,
        "\\phantom{" * 20_000,
        "\x0c" * 50_000 + "rac",
        "\n" * 50_000 + "u",
        "x^{2}+\\frac{1}{2} " * 10_000,
        "word " * 40_000 + "\\pi",
    ],
)
def test_huge_and_deeply_nested_inputs_neither_raise_nor_run_long(source):
    """Linear time and a bounded stack: ~100k characters of the worst shapes
    finish well inside a bound that a quadratic pass would miss by orders of
    magnitude (a quadratic pass over 100k characters takes minutes)."""
    started = time.perf_counter()
    out = detex(source)
    marked = detex(source, marks=True)
    assert has_tex(source)
    assert time.perf_counter() - started < 5.0
    assert len(out.spans) == len(out.text) and len(marked.spans) == len(marked.text)


def test_the_time_is_linear_in_the_input():
    """Doubling the input at most doubles the work, with room for noise (a
    quadratic pass would quadruple it)."""
    unit = "so $x^{2}+\\frac{1}{2}\\sqrt{3}$ and \\textbf{C} {{ \\foo } "

    def best(n: int) -> float:
        source = unit * n
        times = []
        for _ in range(3):
            started = time.perf_counter()
            detex(source, marks=True)
            times.append(time.perf_counter() - started)
        return min(times)

    small, large = best(2_000), best(8_000)
    assert large < small * 8, (small, large)


def test_nesting_past_the_depth_bound_is_kept_as_written():
    depth = tex_plain._MAX_DEPTH
    source = "\\frac{" * (depth + 3) + "1}{2}" + "}{2}" * (depth + 2)
    out = _check(source)
    assert "\\frac{1}{2}" in out.text  # the innermost source, not rewritten
    assert out.text.count("/") >= depth  # every level up to the bound is


@pytest.mark.parametrize(
    "latex, plain_spelling",
    [
        (r"$6 \cdot x^{2}$", "6x^2"),
        (r"$6 \times x^2$", "6x^2"),
        (r"$9.8\,\mathrm{m/s^2}$", "9.8 m/s^2"),
        (r"$\left(x-3\right)^{2}$", "(x-3)^2"),
        (r"$\frac{1}{2}$", "1/2"),
        (r"$\frac{1}{2}x^2$", "1/2 x^2"),
        (r"${1 \over 2}$", "1/2"),
        (r"$2\pi r$", "2πr"),
        (r"$\sqrt{2}$", "√2"),
        (r"$2.5 \times 10^{-3}$", "2.5 × 10^-3"),
        (r"$x \leq 3$", "x ≤ 3"),
        (r"$x \neq 3$", "x ≠ 3"),
        (r"$\Delta H = -92\ \text{kJ}$", "ΔH = -92 kJ"),
        (r"$50\%$", "50%"),
        (r"$O(n \log n)$", "O(n log n)"),
        (r"$\mathrm{H_2O}$", "H_2O"),
        (r"$a_{n} = 2^{n}$", "a_n = 2^n"),
    ],
)
def test_a_latex_spelling_has_the_a34_tokens_of_its_plain_spelling(latex, plain_spelling):
    """What the module is for: the rewrite reads as the plain answer does to
    the A34 tokenizer (learning.checks.answer_tokens)."""
    assert answer_run(plain(latex)) == answer_run(plain_spelling)


def test_the_module_is_pure_stdlib():
    """No I/O and nothing of the app: the imports are `re` and `typing` alone
    (learning.params would be allowed; it is not needed)."""
    tree = ast.parse(Path(tex_plain.__file__).read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
    assert imported == {"__future__", "re", "typing"}
    calls = {getattr(n.func, "id", None) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    assert not calls & {"open", "print", "eval", "exec", "__import__"}
