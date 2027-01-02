import { ChevronDown, Search, Shapes } from "lucide-react";
import { useRef, useState, type DragEvent, type ReactNode } from "react";
import { LOOKS } from "./diagram";
import { t, type TextKey } from "./i18n";
import { FAMILIES, objectName, pictureOf } from "./objects";
import { ShapeSymbol } from "./symbols";
import { Menu, MenuItem } from "./ui";

export const SHAPE_NAMES: Record<(typeof LOOKS)[number], TextKey> = {
  block: "Rounded block",
  box: "Rectangle",
  flat: "Without an edge",
  "strong block": "Dark block",
  decision: "Decision",
  database: "Cylinder",
  chip: "Small element",
  state: "Circle",
};
/** What is dragged from the palette to the image. */
export const DRAGGED = "application/x-t4-look";
const nameOf = (look: string) => (look in SHAPE_NAMES ? t(SHAPE_NAMES[look as keyof typeof SHAPE_NAMES]) : objectName(look));
const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replaceAll("œ", "oe");

interface ListProps {
  value: string;
  onPick: (look: string) => void;
  /** The items can be dragged to the image. */
  draggable?: boolean;
}
interface Props extends ListProps {
  /** Objects that the source draws itself. */
  own: string[];
}

/** Everything that a diagram can hold, shown by its drawing. */
export const DiagramPalette = ({ own, ...list }: Props) => (
  <Palette
    {...list}
    first={[
      { title: t("Shapes"), looks: [...LOOKS] },
      { title: t("Of this diagram"), looks: own },
    ]}
    nameOf={nameOf}
    picture={(look) => <LookPicture look={look} />}
  />
);

interface PaletteProps extends ListProps {
  /** Before the drawn objects. */
  first: { title: string; looks: string[] }[];
  nameOf: (look: string) => string;
  picture: (look: string) => ReactNode;
}

/** What can be added to a figure, by family, with a search in every one. */
export function Palette({ first, nameOf, picture, value, onPick, draggable }: PaletteProps) {
  const [search, setSearch] = useState("");
  const list = useRef<HTMLDivElement>(null);
  const families = [...first, ...FAMILIES.map(({ title, objects }) => ({ title: t(title), looks: Object.keys(objects) }))];
  const wanted = plain(search.trim());
  const goTo = (title: string) => {
    setSearch("");
    requestAnimationFrame(() => list.current?.querySelector(`[data-family="${CSS.escape(title)}"]`)?.scrollIntoView({ block: "start" }));
  };
  const shown = families
    .map(({ title, looks }) => ({ title, looks: looks.filter((look) => plain(`${nameOf(look)} ${look}`).includes(wanted)) }))
    .filter(({ looks }) => looks.length > 0);
  return (
    <div className="palette-panel">
      <div className="search">
        <Search size={14} aria-hidden="true" />
        <input
          type="text"
          value={search}
          placeholder={t("House, server…")}
          aria-label={t("Search an object")}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>
      <Menu
        align="start"
        trigger={
          <button type="button" className="palette-families">
            {t("Families")} <ChevronDown size={14} aria-hidden="true" />
          </button>
        }
      >
        {families
          .filter(({ looks }) => looks.length > 0)
          .map(({ title }) => (
            <MenuItem key={title} onSelect={() => goTo(title)}>
              {title}
            </MenuItem>
          ))}
      </Menu>
      <div className="palette-list" ref={list}>
        {shown.map(({ title, looks }) => (
          <section key={title} data-family={title}>
            <h3>{title}</h3>
            <div className="palette-grid">
              {looks.map((look) => (
                <button
                  key={look}
                  type="button"
                  aria-pressed={value === look}
                  draggable={draggable}
                  onDragStart={(e: DragEvent) => {
                    e.dataTransfer.setData(DRAGGED, look);
                    e.dataTransfer.effectAllowed = "copy";
                  }}
                  onClick={() => onPick(look)}
                >
                  {picture(look)}
                  <small>{nameOf(look)}</small>
                </button>
              ))}
            </div>
          </section>
        ))}
        {shown.length === 0 && <p className="hint">{t("No object has this name. Ask the agent to draw it.")}</p>}
      </div>
    </div>
  );
}

export function LookPicture({ look }: { look: string }) {
  const picture = pictureOf(look);
  return (
    <span className="look-picture" data-drawn={picture !== undefined || undefined}>
      {picture ? (
        <img src={picture} alt="" draggable={false} loading="lazy" />
      ) : look in SHAPE_NAMES ? (
        <ShapeSymbol name={look} />
      ) : (
        <Shapes size={18} aria-hidden="true" />
      )}
    </span>
  );
}
