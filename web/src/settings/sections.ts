import { BookText, ChartSpline, FileCode2, Info, Mic, Palette, Plug, SlidersHorizontal, type LucideIcon } from "lucide-react";
import type { TextKey } from "../i18n";
import type { Section } from "../shared";

export const SECTIONS: { id: Section; icon: LucideIcon; name: TextKey }[] = [
  { id: "general", icon: SlidersHorizontal, name: "General" },
  { id: "appearance", icon: Palette, name: "Appearance" },
  { id: "styles", icon: ChartSpline, name: "Figure styles" },
  { id: "documents", icon: BookText, name: "Document styles" },
  { id: "latex", icon: FileCode2, name: "LaTeX" },
  { id: "providers", icon: Plug, name: "Providers" },
  { id: "voice", icon: Mic, name: "Voice" },
  { id: "about", icon: Info, name: "About" },
];
