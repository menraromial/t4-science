import "katex/dist/katex.min.css";
import Markdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/;

/** Ramène les écritures LaTeX courantes à celles de remark-math, sans toucher au code. */
function normalizeMath(text: string) {
  return text
    .split(CODE)
    .map((part, i) =>
      i % 2
        ? part
        : part
            .replace(/\\\[([\s\S]+?)\\\]/g, (_, body: string) => `$$${body}$$`)
            .replace(/\\\((.+?)\\\)/g, (_, body: string) => `$${body.trim()}$`)
            // une formule seule sur sa ligne est affichée centrée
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

/** Markdown avec tableaux et formules LaTeX. */
export function RichText({ text }: { text: string }) {
  return (
    <div className="rich">
      <Markdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex]}>
        {normalizeMath(text)}
      </Markdown>
    </div>
  );
}
