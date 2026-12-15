// What the frontend's KaTeX shows for each expression (spec §13 A173): the
// renderer side of scripts/katex_visibility.py, which writes the record
// tests/fixtures/katex_visibility.json. Reads JSON lines {"tex", "display"}
// on stdin; writes JSON lines {"ok", "visible"}:
//   ok       KaTeX parses it (throwOnError), with the frontend's options
//            (MarkdownChat.tsx: its macros, strict "ignore");
//   visible  the text a reader sees with throwOnError off (as rehype-katex
//            renders): the HTML tree's text, without what a phantom, a
//            transparent colour or display:none hides. A parse error shows
//            the source, so its `visible` is the source.
// KaTeX comes from the frontend's node_modules: run from the repo root after
// `npm ci` in frontend/ (KATEX_FROM overrides the package.json it resolves from).
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const from = process.env.KATEX_FROM || path.resolve("frontend/package.json");
const katex = createRequire(from)("katex");
const macros = JSON.parse(process.env.KATEX_MACROS || "{}");

function visible(node, out, hidden) {
  if (!node) return;
  const style = node.style || {};
  const off = hidden || style.color === "transparent" || style.visibility === "hidden" || style.display === "none";
  if (typeof node.text === "string" && !(node.children && node.children.length)) {
    if (!off) out.push(node.text);
  }
  for (const child of node.children || []) visible(child, out, off);
}

if (process.argv.includes("--version")) {
  console.log(katex.version);
  process.exit(0);
}
const lines = fs.readFileSync(0, "utf8").split("\n").filter(Boolean);
for (const line of lines) {
  const { tex, display } = JSON.parse(line);
  const options = { displayMode: !!display, strict: "ignore", macros: { ...macros } };
  let ok = true;
  try {
    katex.renderToString(tex, { ...options, throwOnError: true, macros: { ...macros } });
  } catch {
    ok = false;
  }
  const tree = katex.__renderToHTMLTree(tex, { ...options, throwOnError: false });
  const out = [];
  visible(tree, out, false);
  console.log(JSON.stringify({ ok, visible: out.join("") }));
}
