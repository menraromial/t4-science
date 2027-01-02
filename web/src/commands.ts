import type { LucideIcon } from "lucide-react";
import { useEffect } from "react";
import type { TextKey } from "./i18n";

/** Something that Ctrl+K finds by its name. */
export interface Command {
  group: TextKey;
  icon: LucideIcon;
  name: string;
  /** Said after the name: the project of a conversation, a shortcut. */
  hint?: string;
  run: () => void;
}

/** What the screens offer, besides what is always there. */
const offered = new Set<Command[]>();

export function useCommands(commands: Command[]) {
  useEffect(() => {
    offered.add(commands);
    return () => void offered.delete(commands);
  }, [commands]);
}

export const offeredCommands = () => [...offered].flat();

const plain = (text: string) =>
  text.normalize("NFD").replace(/\p{M}/gu, "").replaceAll("œ", "oe").toLowerCase();

/** Commands that hold every word, those that start with the first one before the others. */
export function search(commands: Command[], text: string) {
  const words = plain(text).split(/\s+/).filter(Boolean);
  if (words.length === 0) return commands;
  const ranked = commands.flatMap((command) => {
    const name = plain(command.name);
    const all = `${name} ${plain(command.hint ?? "")}`;
    if (!words.every((word) => all.includes(word))) return [];
    const at = name.indexOf(words[0]!);
    const rank = at === 0 ? 0 : at > 0 && /[\s/_-]/.test(name[at - 1]!) ? 1 : at > 0 ? 2 : 3;
    return [{ command, rank }];
  });
  return ranked.sort((a, b) => a.rank - b.rank).map(({ command }) => command);
}
