import { Check, ChevronDown, Search } from "lucide-react";
import { Popover } from "radix-ui";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { api, type FontList } from "./api";
import { t } from "./i18n";

interface Props {
  label: string;
  /** Missing when the text takes the font of something else. */
  value?: string;
  /** Font used then. */
  otherwise: string;
  /** Says where that font comes from. */
  follow: string;
  onChange: (font: string | undefined) => void;
}

/** Any font of the machine, each one shown with its own letters. */
export function FontPicker({ label, value, otherwise, follow, onChange }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <Popover.Root open={open} onOpenChange={setOpen} modal>
      <Popover.Trigger asChild>
        <button
          type="button"
          className="font-button"
          data-own={Boolean(value)}
          aria-label={`${label}: ${value ?? otherwise}`}
          title={value ? undefined : follow}
        >
          <span style={{ fontFamily: `"${value ?? otherwise}"` }}>{value ?? otherwise}</span>
          <ChevronDown size={14} aria-hidden="true" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content className="fonts" align="end" sideOffset={5} collisionPadding={10}>
          <FontList
            {...{ value, otherwise, follow }}
            onPick={(font) => {
              if (font !== value) onChange(font);
              setOpen(false);
            }}
          />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

interface ListProps extends Pick<Props, "value" | "otherwise" | "follow"> {
  onPick: (font: string | undefined) => void;
}

function FontList({ value, otherwise, follow, onPick }: ListProps) {
  const [fonts, setFonts] = useState<FontList | null>(null);
  const [failed, setFailed] = useState(false);
  const [wanted, setWanted] = useState("");
  const [at, setAt] = useState(0);
  const list = useRef<HTMLDivElement>(null);
  const id = useId();
  useEffect(() => void api.fonts().then(setFonts, () => setFailed(true)), []);

  const words = wanted.toLowerCase().split(/\s+/).filter(Boolean);
  const groups = useMemo(() => {
    if (!fonts) return [];
    const kept = (names: string[]) => names.filter((n) => words.every((w) => n.toLowerCase().includes(w)));
    return [
      { title: t("Usual in publications"), names: kept(fonts.usual) },
      { title: t("Fonts of this machine"), names: kept(fonts.all.filter((n) => !fonts.usual.includes(n))) },
    ].filter((group) => group.names.length > 0);
  }, [fonts, wanted]); // eslint-disable-line react-hooks/exhaustive-deps
  const options: (string | undefined)[] = [
    ...(words.length === 0 ? [undefined] : []),
    ...groups.flatMap((group) => group.names),
  ];

  useEffect(() => {
    list.current?.querySelector('[data-at="true"]')?.scrollIntoView({ block: "nearest" });
  }, [at]);
  useEffect(() => {
    // opens on the font in use
    if (fonts && value) setAt(Math.max(0, options.indexOf(value)));
  }, [fonts]); // eslint-disable-line react-hooks/exhaustive-deps

  const option = (font: string | undefined) => {
    const rank = options.indexOf(font);
    return (
      <div
        key={font ?? ""}
        id={`${id}-${rank}`}
        role="option"
        aria-selected={font === value}
        data-at={rank === at}
        className="font-option"
        onMouseMove={() => setAt(rank)}
        onClick={() => onPick(font)}
      >
        <span style={{ fontFamily: `"${font ?? otherwise}"` }}>{font ?? otherwise}</span>
        {font === undefined && <small>{follow}</small>}
        {font === value && <Check size={14} aria-hidden="true" />}
      </div>
    );
  };
  return (
    <>
      <label className="font-search">
        <Search size={14} aria-hidden="true" />
        <input
          role="combobox"
          aria-expanded="true"
          aria-controls={id}
          aria-activedescendant={`${id}-${at}`}
          aria-label={t("Search for a font")}
          placeholder={t("Search for a font")}
          value={wanted}
          onChange={(e) => {
            setWanted(e.target.value);
            setAt(0);
          }}
          onKeyDown={(e) => {
            const step = { ArrowDown: 1, ArrowUp: -1, PageDown: 8, PageUp: -8 }[e.key];
            if (step) setAt((now) => Math.max(0, Math.min(options.length - 1, now + step)));
            else if (e.key === "Enter" && options.length > 0) onPick(options[at]);
            else return;
            e.preventDefault();
          }}
        />
      </label>
      <div ref={list} id={id} role="listbox" aria-label={t("Font")} className="font-list">
        {words.length === 0 && option(undefined)}
        {groups.map(({ title, names }) => (
          <div key={title} role="group" aria-label={title}>
            <p className="menu-title">{title}</p>
            {names.map(option)}
          </div>
        ))}
        {fonts && options.length === 0 && <p className="hint">{t("No font of this machine has this name.")}</p>}
        {failed && <p className="error-text">{t("The fonts of this machine could not be listed.")}</p>}
      </div>
    </>
  );
}
