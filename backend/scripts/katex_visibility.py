"""Record what the frontend's KaTeX parses and shows (spec §13 A173, round 3).

    cd frontend && npm ci && cd ..                 # KaTeX, as the chat renders with it
    cd backend && python -m scripts.katex_visibility
    # or, with KaTeX installed elsewhere:
    KATEX_FROM=/path/to/frontend/package.json python -m scripts.katex_visibility

writes tests/fixtures/katex_visibility.json, which
tests/test_learning_tex_spans.py reads to pin the leak detector's reading of
LaTeX to KaTeX: every control word learning/tex_signatures.py lets the grammar
accept parses with its signature; every name learning/tex_plain.py marks as
markup is not shown; every argument it takes for hidden is not shown; and no
expression of a seeded fuzz (plus EDGES) the grammar calls typesetting fails to parse.
Re-run it when the frontend's KaTeX, its options or its macros change, or when
a table of learning/tex_tables.py / tex_signatures.py changes, and commit the
fixture with the change. Needs node (scripts/katex_render.mjs does the
rendering); no network, no model, no database.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
from pathlib import Path

from learning import tex_plain
from learning.tex_signatures import SIGNATURES
from learning.tex_tables import _HIDDEN_ARG, _KNOWN_WORDS, KATEX_MACROS

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
FIXTURE = BACKEND / "tests" / "fixtures" / "katex_visibility.json"

_ARGUMENT = {"a": "{42}", "o": "[3]", "t": "{ab}", "c": "{red}", "l": "{2pt}", "L": "2pt", "d": "(", "n": "="}
_SPECIAL = {
    "left": r"\left(42\right)",
    "right": r"\left(42\right)",
    "middle": r"\left(4\middle|2\right)",
    "begin": r"\begin{aligned}a&=b\\c&=d\end{aligned}",
    "over": r"{1\over 2}",
}

#: (what, expression, the secret it must not show)
HIDDEN = [
    ("phantom", r"a\phantom{42}b", "42"),
    ("hphantom", r"a\hphantom{42}b", "42"),
    ("vphantom", r"a\vphantom{42}b", "42"),
    ("hspace length", r"a\hspace{42pt}b", "42"),
    ("color name", r"\color{red}x", "red"),
    ("textcolor name", r"\textcolor{red}{x}", "red"),
    ("colorbox name", r"\colorbox{red}{x}", "red"),
    ("fcolorbox names", r"\fcolorbox{red}{blue}{x}", "red"),
    ("kern length", r"a\kern42pt b", "42"),
    ("mkern length", r"a\mkern42mu b", "42"),
    ("hskip length", r"a\hskip42pt b", "42"),
    ("mskip length", r"a\mskip42mu b", "42"),
    ("line break option", r"\begin{aligned}a\\[42pt]b\end{aligned}", "42"),
    ("line break option, outside an environment", r"a\\[42pt]b", "42"),
    ("environment name", r"\begin{aligned}a&=b\end{aligned}", "aligned"),
    ("array column spec", r"\begin{array}{cc}1&2\end{array}", "cc"),
    ("comment", "x % 42 here", "42"),
    ("null delimiter", r"\left.x\right|", "."),
]
#: commands tex_plain once took for hidden that KaTeX does not support
UNSUPPORTED = [r"a\vspace{42}b", r"a\label{42}b", r"x = \tag{8}", r"a\hspace{42}b", r"\textcolor{42}{x}"]

#: hand-picked edges the grammar once read wrongly (independent fuzzing against
#: KaTeX found each); recorded with the fuzz, so the same rule pins them
EDGES = [
    r"x\over_-", r"x\over ^2", "x\\over'", r"x\over{}^2", r"\over x", r"x\over\,^2", r"{1\over 2\over 3}",
    r"\genfrac{}{}{}{}{1}{2}", r"\genfrac{42}2pt", r"\genfrac({2}", r"\frac\,2", r"\frac\ 2",
    r"\frac\sin x", r"\frac\big( x", r"\sqrt\R", r"x^\bmod", r"\frac\middle|x", r"x_\left(",
    r"{a\\b}", r"a\\[2pt]b", r"\begin{aligned}a%x\end{aligned}b\end{aligned}", r"{x%}",
    r"\left(x%\right)", r"\mod", r"\mod 5", r"a\pmod", r"\not", r"\not=", r"\not}",
    r"\textcolor{42}{x}", r"\hspace{42}", r"\kern 42", r"\left( x \phantom{42}",
]  # fmt: skip

_FUZZ = [
    r"\frac", r"\frac{1}{2}", r"\sqrt", r"\sqrt[3]{x}", r"\left(", r"\right)", r"\left.", r"\right|",
    r"\middle|", r"\begin{aligned}", r"\end{aligned}", r"\begin{array}{cc}", r"\end{array}",
    r"\begin{cases}", r"\end{cases}", r"\begin{bmatrix}", r"\end{bmatrix}", "&", r"\\", r"\\[2pt]",
    "{", "}", "^", "_", "'", "x", "2", "42", " ", "%", "#", r"\text{ab}", r"\text{a^b}", r"\textbf{C}",
    r"\mathbf{A}", r"\phantom{4}", r"\hspace{2em}", r"\hspace{42}", r"\kern2pt", r"\kern 42",
    r"\mkern3mu", r"\textcolor{red}{x}", r"\textcolor{42}{x}", r"\color{blue}", r"\colorbox{red}{x}",
    r"\over", r"\times", r"\cdot", r"\pi", r"\infty", r"\sum", r"\int", r"\limits", r"\sin", r"\log",
    r"\not", "=", r"\big(", r"\Bigl[", r"\overset{a}{b}", r"\binom{n}{k}", r"\genfrac{}{}{}{}{1}{2}",
    r"\pmod{5}", r"\operatorname{lcm}", r"\norm{x}", r"\abs", r"\R", r"\eps", r"\dx", r"\foo",
    r"\vspace{1}", r"\label{a}", r"\tag{1}", r"\,", r"\!", r"\;", r"\ ", "~", r"\{", r"\}", r"\|",
    r"\$", "(", ")", "[", "]", "|", "<", ">", "+", "-", r"\lparen", r"\surd", r"\boxed{4}",
]  # fmt: skip


def _probe(name: str) -> str:
    if name in _SPECIAL:
        return "a" + _SPECIAL[name] + "b"
    return "a\\" + name + "".join(_ARGUMENT[k] for k in SIGNATURES.get(name, "a")) + " b"


def _markup_names() -> set[str]:
    """Every control word tex_plain marks as markup: its name lies in the
    markup of its probe, read as a math span."""
    names = set()
    for name in set(_KNOWN_WORDS) | set(SIGNATURES):
        source = "$" + _probe(name) + "$"
        at = source.find("\\" + name) + 1
        if any(a <= at and at + len(name) <= b for a, b in tex_plain.detex(source).markup):
            names.add(name)
    return names


def _fuzz(n: int, seed: int) -> list[str]:
    rng = random.Random(seed)
    return ["".join(rng.choice(_FUZZ) for _ in range(rng.randint(1, 10))) for _ in range(n)]


def _node(items: list[dict] | None, *args: str) -> str:
    env = {**os.environ, "KATEX_MACROS": json.dumps(KATEX_MACROS)}
    proc = subprocess.run(
        ["node", str(BACKEND / "scripts" / "katex_render.mjs"), *args],
        input="" if items is None else "\n".join(json.dumps(i) for i in items) + "\n",
        capture_output=True,
        text=True,
        cwd=REPO,
        env=env,
        check=True,
    )
    return proc.stdout


def _render(items: list[dict]) -> list[dict]:
    return [json.loads(line) for line in _node(items).splitlines()]


def build() -> dict:
    words = sorted(set(SIGNATURES) | _markup_names() | set(_HIDDEN_ARG))
    fuzz = [(tex, display) for tex in _fuzz(3000, 920) for display in (False,)]
    fuzz += [(tex, True) for tex in _fuzz(600, 173)]
    fuzz += [(tex, False) for tex in EDGES]
    items = [{"tex": _probe(w), "display": False} for w in words]
    items += [{"tex": tex, "display": False} for _, tex, _ in HIDDEN]
    items += [{"tex": tex, "display": False} for tex in UNSUPPORTED]
    items += [{"tex": tex, "display": d} for tex, d in fuzz]
    out = iter(_render(items))
    version = _node(None, "--version").strip()
    return {
        "_comment": __doc__.strip().splitlines()[0] + " Regenerate: see scripts/katex_visibility.py.",
        "katex": version,
        "words": {w: {"tex": _probe(w), **next(out)} for w in words},
        "hidden": [{"what": what, "tex": tex, "secret": secret, **next(out)} for what, tex, secret in HIDDEN],
        "unsupported": [{"tex": tex, **next(out)} for tex in UNSUPPORTED],
        "fuzz": [{"tex": tex, "display": d, "ok": next(out)["ok"]} for tex, d in fuzz],
    }


if __name__ == "__main__":
    FIXTURE.write_text(json.dumps(build(), indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {FIXTURE.relative_to(REPO)}")
