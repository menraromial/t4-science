import "katex/dist/katex.min.css";
import Markdown, { type Components } from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/;

/** Turn the usual LaTeX delimiters into those of remark-math, outside code. */
function normalizeMath(text: string) {
  return text
    .split(CODE)
    .map((part, i) =>
      i % 2
        ? part
        : part
            .replace(/\\\[([\s\S]+?)\\\]/g, (_, body: string) => `$$${body}$$`)
            .replace(/\\\((.+?)\\\)/g, (_, body: string) => `$${body.trim()}$`)
            // a formula alone on its line is centred
            .replace(
              /^([ \t]*)\$\$([\s\S]+?)\$\$[ \t]*$/gm,
              (_, indent: string, body: string) => {
                const lines = body.split("\n").map((l) => l.trim()).filter(Boolean);
                return ["$$", ...lines, "$$"].map((l) => indent + l).join("\n");
              },
            ),
    )
    .join("");
}

const REMARK = [remarkGfm, remarkMath];
const REHYPE = [rehypeKatex];
const COMPONENTS: Components = {
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  ),
};

/** Markdown with tables and LaTeX formulas. */
export function RichText({ text }: { text: string }) {
  return (
    <div className="rich">
      <Markdown remarkPlugins={REMARK} rehypePlugins={REHYPE} components={COMPONENTS}>
        {normalizeMath(text)}
      </Markdown>
    </div>
  );
}
