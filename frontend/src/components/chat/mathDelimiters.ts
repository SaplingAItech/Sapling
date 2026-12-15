/**
 * LaTeX's own math delimiters, as the dollar ones remark-math reads.
 *
 * remark-math knows `$…$` and `$$…$$` only, so a model that writes `\(x^2\)`
 * or `\[ … \]` shows its source. `normalizeMathDelimiters` runs on a message
 * before the markdown is parsed (MarkdownChat.tsx) and rewrites
 *
 *   \( … \)   to   $…$
 *   \[ … \]   to   $$…$$ on one line
 *   $$ … $$   over several lines, with a fence that shares its line with the
 *             math, to the same one line. remark-math reads the rest of the
 *             line `$$\begin{bmatrix}` opens as the block's info string, drops
 *             it, and runs the block to the end of the message.
 *
 * One line, because a `$$` pair inside a line is the one form that means the
 * same thing wherever it stands (a paragraph, a list item, a table cell);
 * `remarkDollarDisplayMath` (displayMath.ts) then has it drawn as display
 * math. TeX reads a line break inside math as a space, so nothing is lost.
 *
 * Left exactly as written: fenced and indented code, inline code spans, an
 * escaped backslash before a bracket (`\\[2pt]` ends a matrix row, `\\(` is a
 * regex in prose), an opener with no closer in its paragraph, an opener whose
 * math would hold a `$`, a backtick or another opener, a `$$` block whose
 * fences stand alone on their lines (remark-math reads that one itself), and
 * math over several lines of a block quote.
 *
 * `\[` and `\(` are also how Markdown escapes a bracket, and this renderer
 * draws study guides, quiz answers and flashcards too. Two rules keep an
 * escaped bracket in prose as Markdown reads it:
 *
 *   - An opener directly after a letter, a digit, `]` or `)` is not math:
 *     `arr\[i\]`, `f\(x\)`, `x\[0\]\[1\]`. Math starts a line or follows a
 *     space or other punctuation (or a formula this function just wrote).
 *   - A `\[…\]` on one line whose body is a reference, not math, stays:
 *     nothing but runs of letters and digits, one of them (`1`, `S1`, `a`,
 *     `sic`) or a list joined by commas or semicolons (`1, 2`), or a range
 *     written tight between runs that hold a digit (`1-3`). Math has an
 *     operator, a command, a script, or two tokens side by side. `\(…\)` has
 *     no such test: `\(x\)` is the commonest formula a model writes.
 *
 * One pass, and no regular expression runs over the text (the only pattern
 * tests one character): every character is read a bounded number of times, so
 * a long unclosed opener costs what its length costs. The result holds nothing
 * this function would rewrite again.
 */

const isSpace = (c: string | undefined): boolean => c === " " || c === "\t" || c === "\r";

/** The index of the line break that ends the line `from` is on (the text's length on the last line). */
function lineEnd(src: string, from: number): number {
  const at = src.indexOf("\n", from);
  return at === -1 ? src.length : at;
}

/** Whether nothing but spaces stands in `src[from, to)`. */
function blankBetween(src: string, from: number, to: number): boolean {
  for (let k = from; k < to; k++) if (!isSpace(src[k])) return false;
  return true;
}

/** Whether the line starting at `from` is blank, or past the end: a paragraph ends before it. */
function blankLineAt(src: string, from: number): boolean {
  let k = from;
  while (isSpace(src[k])) k++;
  return k >= src.length || src[k] === "\n";
}

/** How many times `ch` repeats from `at`. */
function runLength(src: string, at: number, ch: string): number {
  let k = at;
  while (src[k] === ch) k++;
  return k - at;
}

/** The backslash of the `\)` or `\]` that closes TeX math opened before
 *  `from`, or -1: the paragraph ended first, or the math would hold something
 *  the dollar form cannot (see the file comment). */
function closeOfTexMath(src: string, from: number, closer: ")" | "]"): number {
  for (let j = from; j < src.length; j++) {
    const c = src[j];
    if (c === "$" || c === "`") return -1;
    if (c === "\n" && blankLineAt(src, j + 1)) return -1;
    if (c !== "\\") continue;
    const next = src[j + 1];
    if (next === closer) return j;
    if (next === "(" || next === "[" || next === ")" || next === "]") return -1;
    // `$…$` ends at its first `$`, escaped or not; `$$…$$` only at a pair.
    if (next === "$" && closer === ")") return -1;
    if (next !== "\n") j++; // a pair: `\\`, `\{`, `\$`
  }
  return -1;
}

/** The `$$` that closes a `$$` opened before `from`, in the same paragraph, or -1. */
function closeOfDollars(src: string, from: number): number {
  for (let j = from; j < src.length; j++) {
    const c = src[j];
    if (c === "\n" && blankLineAt(src, j + 1)) return -1;
    if (c === "\\" && src[j + 1] !== "\n") j++;
    if (c !== "$") continue;
    const run = runLength(src, j, "$");
    if (run === 2) return j;
    j += run - 1;
  }
  return -1;
}

/** A letter or a digit, in any script. It tests one character: nothing to backtrack over. */
const WORD_CHAR = /[\p{L}\p{N}]/u;

const isDigit = (c: string): boolean => c >= "0" && c <= "9";

/** Whether the body of a `\[…\]` reads as a reference or an index and not as
 *  math (the second rule of the file comment). */
function citationLike(body: string): boolean {
  if (body.includes("\n")) return false; // a reference does not run over lines
  const text = body.trim();
  let rangeEnd = false; // the run being read closes a range: it must hold a digit
  let k = 0;
  while (k < text.length) {
    const start = k;
    let hasDigit = false;
    for (; k < text.length && WORD_CHAR.test(text[k]); k++) hasDigit ||= isDigit(text[k]);
    // no run where one must stand (an operator, a command, "-1"), or "1-b"
    if (k === start || (rangeEnd && !hasDigit)) return false;
    rangeEnd = false;
    if (k === text.length) return true;
    if (text[k] === "-" || text[k] === "–") {
      if (!hasDigit) return false; // "a-b", "n-1": a difference
      rangeEnd = true;
      k++;
      continue;
    }
    while (isSpace(text[k])) k++;
    if (text[k] !== "," && text[k] !== ";") return false; // "x = 1", "x^2", two tokens side by side
    k++;
    while (isSpace(text[k])) k++;
  }
  return true;
}

/** A line of math without its TeX comment (`%` to the end of the line). */
function withoutComment(line: string): string {
  for (let k = 0; k < line.length; k++) {
    if (line[k] === "\\") k++;
    else if (line[k] === "%") return line.slice(0, k);
  }
  return line;
}

/** Math written over several lines, as one line. */
function onOneLine(math: string): string {
  if (!math.includes("\n")) return math.trim();
  return math
    .split("\n")
    .map((line) => withoutComment(line).trim())
    .filter(Boolean)
    .join(" ");
}

/** The width of the list marker at `at` with the spaces after it ("- ", "12. "), or 0. */
function listMarkerWidth(src: string, at: number, end: number): number {
  let mark = 0;
  if (src[at] === "-" || src[at] === "*" || src[at] === "+") {
    mark = 1;
  } else {
    let digits = 0;
    while (digits < 9 && src[at + digits] >= "0" && src[at + digits] <= "9") digits++;
    if (digits > 0 && (src[at + digits] === "." || src[at + digits] === ")")) mark = digits + 1;
  }
  if (mark === 0) return 0;
  let spaces = 0;
  while (at + mark + spaces < end && isSpace(src[at + mark + spaces])) spaces++;
  if (spaces === 0) return at + mark === end ? mark + 1 : 0;
  return mark + (spaces > 4 ? 1 : spaces);
}

interface Line {
  /** Code, a fence line or a blank line: nothing on it is read. */
  opaque: boolean;
  /** Its line break. */
  end: number;
  /** Where its text starts: past the indent, a `>` and a list marker. */
  content: number;
  /** Inside a block quote. */
  quoted: boolean;
}

/** Which lines are code. Markdown's block rules, as far as this needs them:
 *  fences, code by indentation (four columns past the list item it is in,
 *  after a blank line), list items and block quotes. Where it cannot tell, a
 *  line counts as code and stays as written. */
class Blocks {
  private fence: { ch: string; length: number } | null = null;
  private afterBlank = true;
  private afterCode = false;
  /** The content column of each open list item, outermost first. */
  private readonly items: number[] = [];

  constructor(private readonly src: string) {}

  enter(start: number): Line {
    const { src } = this;
    const end = lineEnd(src, start);
    let k = start;
    let col = 0;
    let quoted = false;
    for (; k < end; k++) {
      if (src[k] === ">") quoted = true;
      else if (!isSpace(src[k])) break;
      col += src[k] === "\t" ? 4 - (col % 4) : 1;
    }
    const opaque: Line = { opaque: true, end, content: k, quoted };
    if (this.fence) {
      if (this.closesFence(k, end)) this.fence = null;
      return opaque;
    }
    if (k === end) {
      this.afterBlank = true;
      return opaque;
    }
    while (this.items.length > 0 && col < this.items[this.items.length - 1]) this.items.pop();
    const base = this.items[this.items.length - 1] ?? 0;
    const indentedCode = col - base >= 4 && (this.afterBlank || this.afterCode);
    this.afterBlank = false;
    this.afterCode = indentedCode;
    if (indentedCode || this.opensFence(k, end)) return opaque;
    const marker = listMarkerWidth(src, k, end);
    if (marker > 0) this.items.push(col + marker);
    return { opaque: false, end, content: Math.min(k + marker, end), quoted };
  }

  private opensFence(at: number, end: number): boolean {
    const ch = this.src[at];
    if (ch !== "`" && ch !== "~") return false;
    const length = runLength(this.src, at, ch);
    if (length < 3) return false;
    // a backtick fence's info string holds no backtick (that is a code span)
    if (ch === "`" && this.src.slice(at + length, end).includes("`")) return false;
    this.fence = { ch, length };
    return true;
  }

  private closesFence(at: number, end: number): boolean {
    const fence = this.fence;
    if (!fence || this.src[at] !== fence.ch) return false;
    const length = runLength(this.src, at, fence.ch);
    return length >= fence.length && blankBetween(this.src, at + length, end);
  }
}

/** Where each backtick run of a paragraph stands, by its length: a code span
 *  closes at the next run as long as the one that opened it. Indexed once per
 *  paragraph, so a ladder of unclosed runs is still read once. */
class CodeSpans {
  private until = -1;
  private runs = new Map<number, number[]>();
  private next = new Map<number, number>();

  constructor(private readonly src: string) {}

  /** The run of `length` backticks at or after `from` in its paragraph, or -1. */
  closer(from: number, length: number): number {
    if (from >= this.until) this.index(from);
    const at = this.runs.get(length);
    if (!at) return -1;
    let n = this.next.get(length) ?? 0;
    while (n < at.length && at[n] < from) n++;
    this.next.set(length, n);
    return n < at.length ? at[n] : -1;
  }

  private index(from: number): void {
    const { src } = this;
    this.runs = new Map();
    this.next = new Map();
    let j = from;
    for (; j < src.length; j++) {
      if (src[j] === "\n" && blankLineAt(src, j + 1)) break;
      if (src[j] !== "`") continue;
      const length = runLength(src, j, "`");
      const at = this.runs.get(length);
      if (at) at.push(j);
      else this.runs.set(length, [j]);
      j += length - 1;
    }
    this.until = j;
  }
}

class Normalizer {
  private out = "";
  /** How far the source has been copied into `out`. */
  private copied = 0;
  private line: Line = { opaque: false, end: 0, content: 0, quoted: false };
  private readonly blocks: Blocks;
  private readonly spans: CodeSpans;

  constructor(private readonly src: string) {
    this.blocks = new Blocks(src);
    this.spans = new CodeSpans(src);
  }

  run(): string {
    const { src } = this;
    let i = 0;
    while (i < src.length) {
      if (i === 0 || src[i - 1] === "\n") {
        this.line = this.blocks.enter(i);
        if (this.line.opaque) {
          i = this.line.end + 1;
          continue;
        }
      }
      const c = src[i];
      if (c === "\\") i = this.backslash(i);
      else if (c === "`") i = this.ticks(i);
      else if (c === "$") i = this.dollars(i);
      else i++;
    }
    return this.copied === 0 ? src : this.out + src.slice(this.copied);
  }

  private backslash(i: number): number {
    const next = this.src[i + 1];
    if ((next === "(" || next === "[") && this.opensMath(i)) return this.texMath(i, next === "(" ? ")" : "]");
    // a pair (`\\`, `\$`, an escaped bracket or backtick); a line break stays a line start
    return next === undefined || next === "\n" ? i + 1 : i + 2;
  }

  /** Whether a `\(` or `\[` at `open` stands where math can start (the first
   *  rule of the file comment): not directly after a letter, a digit, `]` or
   *  `)`. A formula just written before it counts as math, not as its `)`. */
  private opensMath(open: number): boolean {
    if (open === this.copied) return true; // the start of the text, or right after a formula
    const before = this.src[open - 1];
    return before !== "]" && before !== ")" && !WORD_CHAR.test(before);
  }

  private texMath(open: number, closer: ")" | "]"): number {
    const { src } = this;
    const close = closeOfTexMath(src, open + 2, closer);
    if (close === -1) return open + 2;
    if (closer === "]" && citationLike(src.slice(open + 2, close))) return open + 2;
    return this.rewrite(open, close, closer === ")" ? "$" : "$$") ? close + 2 : open + 2;
  }

  private ticks(i: number): number {
    const length = runLength(this.src, i, "`");
    const close = this.spans.closer(i + length, length);
    return close === -1 ? i + length : close + length;
  }

  private dollars(i: number): number {
    const { src } = this;
    const run = runLength(src, i, "$");
    if (run !== 2) return i + run;
    if (i === this.line.content && blankBetween(src, i + 2, lineEnd(src, i))) return this.endOfDollarBlock(i);
    const close = closeOfDollars(src, i + 2);
    if (close === -1) return i + 2;
    if (src.slice(i + 2, close).includes("\n")) this.rewrite(i, close, "$$");
    return close + 2;
  }

  /** The end of the block a `$$` alone on its line opens, as remark-math reads
   *  it: the line break after the next line of only `$$`, or the text's end. */
  private endOfDollarBlock(open: number): number {
    const { src } = this;
    let end = lineEnd(src, open);
    while (end < src.length) {
      const start = end + 1;
      end = lineEnd(src, start);
      let k = start;
      while (k < end && (isSpace(src[k]) || src[k] === ">")) k++;
      const run = runLength(src, k, "$");
      if (run >= 2 && blankBetween(src, k + run, end)) return end;
    }
    return src.length;
  }

  /** `src[open, close + 2)`, a delimiter pair around math, as `fence` around
   *  the math on one line. False, and nothing written, when there is no math
   *  or it runs over several lines of a block quote (their `>` is in it). */
  private rewrite(open: number, close: number, fence: "$" | "$$"): boolean {
    const { src } = this;
    const body = src.slice(open + 2, close);
    if (this.line.quoted && body.includes("\n")) return false;
    const math = onOneLine(body);
    if (!math) return false;
    const end = close + 2;
    // a `$` touching the fence would join it: `$a$$b$` is one formula
    const before = this.endsWithDollar(open) ? " " : "";
    const after = src[end] === "$" ? " " : "";
    this.out += src.slice(this.copied, open) + before + fence + math + fence + after;
    this.copied = end;
    return true;
  }

  /** Whether the text before `at`, as it will be written, ends with a `$` that is not escaped. */
  private endsWithDollar(at: number): boolean {
    if (at === this.copied) return this.out.endsWith("$");
    return this.src[at - 1] === "$" && this.src[at - 2] !== "\\";
  }
}

/** `markdown` with its `\(…\)` and `\[…\]` math in dollar delimiters (see the file comment). */
export function normalizeMathDelimiters(markdown: string): string {
  if (!markdown.includes("\\(") && !markdown.includes("\\[") && !markdown.includes("$$")) return markdown;
  return new Normalizer(markdown).run();
}
