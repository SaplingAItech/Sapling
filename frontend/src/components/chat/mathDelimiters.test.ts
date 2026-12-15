import { describe, expect, it } from "vitest";
import { normalizeMathDelimiters as norm } from "./mathDelimiters";

const R = String.raw;

describe("normalizeMathDelimiters: LaTeX's delimiters become dollar ones", () => {
  it("rewrites \\(…\\) as $…$", () => {
    expect(norm(R`The square \( x^2 \) grows.`)).toBe("The square $x^2$ grows.");
    expect(norm(R`\(a\), then \(\frac{a+b}{c}\).`)).toBe(R`$a$, then $\frac{a+b}{c}$.`);
  });

  it("rewrites \\[…\\] as $$…$$ on one line, where it stands", () => {
    expect(norm(R`So \[ x = 1 \] holds.`)).toBe("So $$x = 1$$ holds.");
    expect(norm("\\[\n\\begin{bmatrix} 1 & 2 \\\\ 3 & 4 \\end{bmatrix}\n\\]")).toBe(
      R`$$\begin{bmatrix} 1 & 2 \\ 3 & 4 \end{bmatrix}$$`,
    );
  });

  it("joins the lines of the math: a line break in TeX math is a space", () => {
    const src = "\\[\n\\begin{aligned}\n  a &= b \\\\\n  c &= d\n\\end{aligned}\n\\]";
    expect(norm(src)).toBe(R`$$\begin{aligned} a &= b \\ c &= d \end{aligned}$$`);
    expect(norm("\\( a +\n b \\)")).toBe("$a + b$");
  });

  it("drops a TeX comment with its line, and keeps an escaped percent", () => {
    expect(norm("\\[\na % the first term\n+ b\n\\]")).toBe("$$a + b$$");
    expect(norm("\\[\n50\\% % half\n\\cdot x\n\\]")).toBe(R`$$50\% \cdot x$$`);
  });

  it("keeps a list item's math in the item (its indent is not part of the math)", () => {
    const src = "1. Compute:\n   \\[\n   x = 1 \\\\\n   y = 2\n   \\]\n2. Then \\[ z = 3 \\] holds.";
    expect(norm(src)).toBe("1. Compute:\n   $$x = 1 \\\\ y = 2$$\n2. Then $$z = 3$$ holds.");
  });

  it("converts a paragraph of a list item that is indented four columns", () => {
    // four spaces after a blank line is code at the top level, but not past a "1. " marker
    expect(norm("1. Step\n\n    \\( x \\) is next")).toBe("1. Step\n\n    $x$ is next");
    expect(norm("- a\n  - b\n\n    \\( x \\)")).toBe("- a\n  - b\n\n    $x$");
  });

  it("keeps two formulas apart when their dollars would touch", () => {
    expect(norm(R`\(a\)\(b\)`)).toBe("$a$ $b$");
    expect(norm(R`$a$\(b\)$c$`)).toBe("$a$ $b$ $c$");
    // an escaped dollar is a currency sign, not a delimiter: nothing to keep apart
    expect(norm(R`costs \$\(p\)`)).toBe(R`costs \$$p$`);
  });

  it("allows an escaped dollar in display math, where $$ only ends at a pair", () => {
    expect(norm(R`\[ \text{cost} = \$5 \]`)).toBe(R`$$\text{cost} = \$5$$`);
  });
});

describe("normalizeMathDelimiters: a multi-line $$ block that shares a line with its math", () => {
  it("puts a matrix whose fences hug it on one line", () => {
    const src = "$$\\begin{bmatrix}\n1 & 2 \\\\\n3 & 4\n\\end{bmatrix}$$";
    expect(norm(src)).toBe(R`$$\begin{bmatrix} 1 & 2 \\ 3 & 4 \end{bmatrix}$$`);
  });

  it("does the same when only one fence hugs, or the block starts inside a line", () => {
    expect(norm("$$ x = 1\n+ 2 $$")).toBe("$$x = 1 + 2$$");
    expect(norm("$$\\begin{aligned}\na &= b\n\\end{aligned}\n$$")).toBe(R`$$\begin{aligned} a &= b \end{aligned}$$`);
    expect(norm("We get $$\nx = 1\n$$ and more.")).toBe("We get $$x = 1$$ and more.");
  });

  it("leaves a block whose fences stand alone on their lines to remark-math", () => {
    for (const src of [
      "$$\nx = 1\n$$",
      "Before\n$$\n\\frac{1}{2}\n$$\nafter",
      "- item\n  $$\n  x\n  $$",
      "$$\na\n\nb\n$$", // a blank line inside: still one block to remark-math
    ]) {
      expect(norm(src)).toBe(src);
    }
  });

  it("reads past such a block and goes on after it", () => {
    expect(norm("$$\na\n\nb\n$$\nThen \\(c\\) and $$d$$.")).toBe("$$\na\n\nb\n$$\nThen $c$ and $$d$$.");
  });

  it("leaves $$…$$ on one line, and single dollars, as written", () => {
    for (const src of [
      "$$x = 1$$",
      "So $$x = 1$$ holds, and $y$ too.",
      "It costs $5 today.",
      "Between $5 and $10 total.",
      "$$$ is slang, and $$ alone is not math",
    ]) {
      expect(norm(src)).toBe(src);
    }
  });
});

describe("normalizeMathDelimiters: what it must not touch", () => {
  it("fenced code, with backticks or tildes, closed or not", () => {
    for (const src of [
      "```\n\\( x \\) and \\[ y \\]\n```",
      "```tex\n\\[\nx\n\\]\n```\n",
      "~~~\n\\( x \\)\n~~~",
      "````md\n```\n\\( x \\)\n```\n````",
      "```\n\\( x \\) with no closing fence",
      "- item\n  ```\n  \\( x \\)\n  ```",
      "> ```\n> \\( x \\)\n> ```",
      "```\n$$a\nb$$\n```",
    ]) {
      expect(norm(src)).toBe(src);
    }
  });

  it("goes on after a fence closes", () => {
    expect(norm("```\n\\(a\\)\n```\n\\(b\\)")).toBe("```\n\\(a\\)\n```\n$b$");
  });

  it("indented code", () => {
    for (const src of [
      "    \\( x \\)",
      "Text\n\n    \\( x \\)\n    \\[ y \\]\n\nmore",
      "Text\n\n\t\\( x \\)",
      "    first\n\n    \\( second chunk of the same block \\)",
    ]) {
      expect(norm(src)).toBe(src);
    }
    // not code: an indented line that continues a paragraph
    expect(norm("Text\n    \\( x \\)")).toBe("Text\n    $x$");
  });

  it("inline code spans", () => {
    for (const src of [
      "Write `\\(` to open and `\\)` to close.",
      "The span ``a ` \\( x \\)`` is code.",
      "A span over\n`two \\( lines\nof \\) code` here.",
      "`$$a\nb$$`",
    ]) {
      expect(norm(src)).toBe(src);
    }
    // an opener that never closes is not a span
    expect(norm("a ` stray tick, then \\(x\\)")).toBe("a ` stray tick, then $x$");
    expect(norm("an escaped \\` tick, then \\(x\\), and `code`")).toBe("an escaped \\` tick, then $x$, and `code`");
  });

  it("a backslash that is itself escaped: \\\\( and \\\\[", () => {
    for (const src of [
      R`A row ends with \\[2pt] in a matrix.`,
      R`$$\begin{bmatrix} 1 & 2 \\[2pt] 3 & 4 \end{bmatrix}$$`,
      R`The regex \\(a|b\\) and \\[a-z\\] in prose.`,
      R`$a \\( b \\)$`,
    ]) {
      expect(norm(src)).toBe(src);
    }
    // three backslashes: an escaped one, then a real opener
    expect(norm(R`\\\(x\)`)).toBe(R`\\$x$`);
  });

  it("an escaped backslash inside the math is not a closer", () => {
    expect(norm(R`\[ a \\ b \\] c \]`)).toBe(R`$$a \\ b \\] c$$`);
    expect(norm("\\[\n\\begin{bmatrix} 1 \\\\[2pt] 2 \\end{bmatrix}\n\\]")).toBe(R`$$\begin{bmatrix} 1 \\[2pt] 2 \end{bmatrix}$$`);
  });

  it("an opener with no closer, and a closer with no opener", () => {
    for (const src of [
      R`An opener \( with no end`,
      R`An opener \[ with no end`,
      R`A stray \) and a stray \] alone`,
      "An opener \\( whose closer\n\nis in another paragraph \\)",
      R`Mismatched \( x \]`,
      R`Empty \(\) and \[ \]`,
      "$$ with no closing pair\nin this paragraph",
    ]) {
      expect(norm(src)).toBe(src);
    }
  });

  it("an opener whose math would hold another opener: only the inner pair is math", () => {
    expect(norm(R`\( a \( b \) c \)`)).toBe(R`\( a $b$ c \)`);
    expect(norm(R`\[ a \( b \) c \]`)).toBe(R`\[ a $b$ c \]`);
  });

  it("an opener whose math would hold a dollar or a backtick", () => {
    for (const src of [
      R`\( a $ b \)`,
      R`\( \text{costs \$5} \)`,
      "\\( is the opener, `x` is code, \\) the closer",
    ]) {
      expect(norm(src)).toBe(src);
    }
  });

  it("math over several lines of a block quote (each line carries its >)", () => {
    const src = "> \\[\n> x = 1\n> \\]";
    expect(norm(src)).toBe(src);
    expect(norm("> $$a\n> b$$")).toBe("> $$a\n> b$$");
    // on one line there is nothing to join
    expect(norm(R`> So \( x \) and \[ y \].`)).toBe("> So $x$ and $$y$$.");
  });

  it("text with none of it is returned as it is", () => {
    const src = "Plain **markdown** with a [link](https://example.com) and $x$.";
    expect(norm(src)).toBe(src);
    expect(norm("")).toBe("");
  });
});

/** A small deterministic generator (mulberry32), so a failure can be replayed. */
function rng(seed: number): () => number {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const PIECES = [
  "\\(", "\\)", "\\[", "\\]", "\\\\", "\\", "$", "$$", "$$$", "\\$", "`", "``", "```", "~~~",
  "\n", "\n\n", "    ", "  ", " ", "> ", "- ", "1. ", "%", "x", "a = b", "\\frac{1}{2}", "&", "\t",
];

describe("normalizeMathDelimiters: properties", () => {
  it("is idempotent", () => {
    for (const src of [
      R`\( x \) and \[ y \]`,
      R`\(a\)\(b\)`,
      R`\( a \( b \) c \)`,
      R`$\(x\)$`,
      R`$\[x\]`,
      "$$\\begin{bmatrix}\n1 & 2\n\\end{bmatrix}$$",
      "1. \\[\n   x\n   \\]\n\n    \\( y \\)",
    ]) {
      const once = norm(src);
      expect(norm(once)).toBe(once);
    }
  });

  it("is idempotent on 4000 random mixes of delimiters, code marks and line breaks", () => {
    const next = rng(20261215);
    for (let n = 0; n < 4000; n++) {
      let src = "";
      const length = 1 + Math.floor(next() * 24);
      for (let k = 0; k < length; k++) src += PIECES[Math.floor(next() * PIECES.length)];
      const once = norm(src);
      expect(norm(once), JSON.stringify(src)).toBe(once);
    }
  });

  it("reads a long hostile input in linear time", () => {
    const n = 40_000;
    const hostile = [
      "\\( ".repeat(n), // openers that never close
      "\\[ x ".repeat(n),
      "\\( " + "a".repeat(4 * n), // one opener, a long run with no closer
      "\\(" + " \\\\".repeat(2 * n), // escaped backslashes all the way
      "$$ a\n".repeat(n), // dollar pairs that each close on the next line
      "$$ " + "a ".repeat(2 * n),
      // (the leading formula takes these two past the "nothing to do" exit)
      "\\(x\\) " + Array.from({ length: 600 }, (_, k) => "`".repeat(k + 1)).join(" "), // a ladder of unclosed code spans
      "\\(x\\) " + "` a ".repeat(n), // code spans, each closed by the next tick
      ("\\( x" + " ".repeat(40) + "\n").repeat(n / 4), // many lines, each looked ahead for a blank one
      "\\( a $ ".repeat(n),
      "- ".repeat(2 * n) + "\\( x \\)",
    ];
    for (const src of hostile) {
      const started = performance.now();
      const out = norm(src);
      const took = performance.now() - started;
      expect(out.length).toBeGreaterThan(0);
      // Linear work on these is a few milliseconds; a quadratic scan of the
      // same input is tens of seconds. The bound only has to tell those apart.
      expect(took, `${src.slice(0, 12)}… (${src.length} chars)`).toBeLessThan(1500);
    }
  });
});
