import type { ProviderKind } from "./api";

const FILES = import.meta.glob<string>("./logos/*.svg", {
  eager: true,
  query: "?url",
  import: "default",
});
const address = (logo: string) => FILES[`./logos/${logo}.svg`];

/** Drawn in one colour, which follows the theme. */
const PLAIN = new Set([
  "anthropic", "githubcopilot", "grok", "groq", "kimi", "lmstudio", "ollama", "openai", "opencode",
]);

/** From the words found in the name, the command or the address of a provider. */
const WORDS: [RegExp, string][] = [
  [/openrouter/, "openrouter"],
  [/opencode/, "opencode"],
  [/openhands/, "openhands"],
  [/copilot/, "githubcopilot"],
  [/anthropic/, "anthropic"],
  [/antigravity|^agy /, "antigravity"],
  [/gemini cli|^gemini /, "geminicli"],
  [/gemini|googleapis/, "gemini"],
  [/codex/, "codex"],
  [/claude/, "claude"],
  [/kimi|moonshot/, "kimi"],
  [/mistral|vibe/, "mistral"],
  [/deepseek/, "deepseek"],
  [/groq/, "groq"],
  [/grok|x\.ai/, "grok"],
  [/ollama|:11434/, "ollama"],
  [/lm ?studio|:1234/, "lmstudio"],
  [/vllm/, "vllm"],
  [/qwen/, "qwen"],
  [/openai/, "openai"],
];

interface Described {
  name: string;
  kind: ProviderKind;
  command?: string;
  base_url?: string;
}

function logoOf({ name, kind, command, base_url }: Described) {
  if (kind === "claude" || kind === "codex") return kind;
  for (const text of [name, command ?? "", base_url ?? ""]) {
    const found = WORDS.find(([word]) => word.test(text.toLowerCase()));
    if (found) return found[1];
  }
  return "";
}

/** Logo of a provider, or its initial when it is not a known one. */
export function Logo({ of, size = 16 }: { of: Described; size?: number }) {
  const logo = logoOf(of);
  const url = address(logo);
  const box = { width: size, height: size };
  if (!url) {
    return (
      <span className="logo initial" style={{ ...box, fontSize: size * 0.6 }} aria-hidden="true">
        {of.name.trim().charAt(0).toUpperCase() || "?"}
      </span>
    );
  }
  if (PLAIN.has(logo)) {
    return <span className="logo plain" style={{ ...box, maskImage: `url(${url})` }} aria-hidden="true" />;
  }
  return <img className="logo" src={url} style={box} alt="" />;
}
