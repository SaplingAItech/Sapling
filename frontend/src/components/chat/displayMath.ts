/**
 * Display math in the chat's markdown (MarkdownChat.tsx), where remark-math
 * and rehype-katex leave it short.
 */
import { visit } from "unist-util-visit";

/**
 * remark plugin: `$$…$$` inside a line is display math, as it is in LaTeX.
 *
 * remark-math draws a `$$` pair as display math only when each fence has a
 * line to itself; inside a line ("so $$x = 1$$ holds", a list item's
 * "$$\begin{bmatrix}…\end{bmatrix}$$") it is inline math, set in text style.
 * This marks that node as display, so rehype-katex sets it as a block
 * (`.katex-display`) wherever it stands. `normalizeMathDelimiters` relies on
 * it: `\[…\]` becomes a `$$` pair on one line.
 */
export function remarkDollarDisplayMath() {
  return (tree: unknown, file: { value?: unknown }) => {
    const source = String(file.value ?? "");
    visit(tree as never, "inlineMath", (node: never) => {
      const math = node as {
        position?: { start?: { offset?: number } };
        data?: { hProperties?: Record<string, unknown> };
      };
      const start = math.position?.start?.offset;
      if (start === undefined || !source.startsWith("$$", start)) return;
      const data = math.data || (math.data = {});
      // rehype-katex reads `math-display` as display mode
      data.hProperties = { ...data.hProperties, className: ["language-math", "math-display"] };
    });
  };
}
