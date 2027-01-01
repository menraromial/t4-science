import { useEffect, useState, type ReactNode } from "react";
import { Choice, ColorField, Field, GridIcon, LineIcon, MarkerIcon, Slider, Toggle } from "./controls";
import { AXES_PRESETS, COLORMAPS, PALETTES, withPalette, type AxesPreset } from "./presets";
import type {
  FigureElement,
  LegendPart,
  LineStyle,
  Marker,
  Preview,
  Style,
  StyleEditor,
  TextPart,
  Trace,
} from "./style";

type Section = "figure" | "series" | "axes" | "legende" | "textes";

const SECTIONS: { id: Section; name: string }[] = [
  { id: "figure", name: "Ensemble" },
  { id: "series", name: "Courbes" },
  { id: "axes", name: "Axes et grille" },
  { id: "legende", name: "Légende" },
  { id: "textes", name: "Textes" },
];

const LINE_OPTIONS: { value: LineStyle; label: string; icon: ReactNode }[] = [
  { value: "-", label: "Plein", icon: <LineIcon dash="" /> },
  { value: "--", label: "Tirets", icon: <LineIcon dash="6 3" /> },
  { value: ":", label: "Pointillé", icon: <LineIcon dash="2 2.5" /> },
  { value: "-.", label: "Tiret et point", icon: <LineIcon dash="7 2.5 2 2.5" /> },
];
const MARKER_OPTIONS = (
  [
    ["aucun", "Sans marqueur"],
    ["o", "Rond"],
    ["s", "Carré"],
    ["^", "Triangle"],
    ["v", "Triangle inversé"],
    ["D", "Losange"],
    ["P", "Croix"],
  ] as [Marker, string][]
).map(([value, label]) => ({ value, label, icon: <MarkerIcon shape={value} /> }));

interface Props {
  editor: StyleEditor;
  selected: string;
  onSelect: (id: string) => void;
}

/** Section où se règle un élément choisi sur la figure. */
function sectionOf(id: string, preview: Preview | null): Section | null {
  if (id === "axes") return "axes";
  const element = preview?.elements.find((e) => e.id === id);
  if (!element) return null;
  if (element.genre === "texte") return "textes";
  return element.genre === "legende" ? "legende" : "series";
}

export function StylePanel({ editor, selected, onSelect }: Props) {
  const { preview, style, change } = editor;
  const [section, setSection] = useState<Section>("figure");
  const target = sectionOf(selected, preview);
  useEffect(() => {
    if (target) setSection(target);
    // une nouvelle sélection ouvre sa section, même si c'est le même type d'élément
  }, [selected, target]);

  if (!preview) {
    return (
      <p className="hint style-empty">
        {editor.error ? "Ce script doit d'abord produire une figure." : "Préparation de la figure…"}
      </p>
    );
  }
  const common = { preview, style, change, selected, onSelect };
  return (
    <div className="style-panel">
      <div className="style-actions">
        <button disabled={!editor.canUndo} onClick={editor.undo} title="Ctrl+Z">
          Annuler
        </button>
        <button disabled={!editor.canRedo} onClick={editor.redo} title="Ctrl+Maj+Z">
          Rétablir
        </button>
        <button
          className="quiet"
          disabled={Object.keys(style).length === 0}
          onClick={() => change({})}
        >
          Tout remettre d'origine
        </button>
      </div>
      <div className="section-tabs" role="tablist" aria-label="Partie de la figure">
        {SECTIONS.map(({ id, name }) => (
          <button
            key={id}
            role="tab"
            aria-selected={section === id}
            onClick={() => {
              setSection(id);
              onSelect("");
            }}
          >
            {name}
          </button>
        ))}
      </div>
      <div className="style-body" role="tabpanel">
        {section === "figure" && <WholeFigure {...common} />}
        {section === "series" && <Traces {...common} />}
        {section === "axes" && <Axes {...common} />}
        {section === "legende" && <Legend {...common} />}
        {section === "textes" && <Texts {...common} />}
      </div>
      {editor.error && (
        <p className="error-text" role="alert">
          Ce réglage n'a pas pu être dessiné : {editor.error}
        </p>
      )}
    </div>
  );
}

interface SectionProps {
  preview: Preview;
  style: Style;
  change: StyleEditor["change"];
  selected: string;
  onSelect: (id: string) => void;
}

function WholeFigure({ preview, style, change }: SectionProps) {
  const part = style.figure ?? {};
  const set = (next: Partial<typeof part>, merge?: string) =>
    change({ ...style, figure: { ...part, ...next } }, merge);
  const active = AXES_PRESETS.find((p) => JSON.stringify(p.axes) === JSON.stringify(style.axes ?? {}));
  return (
    <>
      <h3>Habillage</h3>
      <div className="presets">
        {AXES_PRESETS.map((preset) => (
          <button
            key={preset.id}
            aria-pressed={active?.id === preset.id}
            onClick={() => change({ ...style, axes: preset.axes })}
          >
            <PresetIcon preset={preset} />
            {preset.name}
          </button>
        ))}
      </div>
      <h3>Couleurs</h3>
      <div className="palettes">
        <button onClick={() => change(withPalette(style, preview, null))}>Origine</button>
        {PALETTES.map((palette) => (
          <button key={palette.id} onClick={() => change(withPalette(style, preview, palette))}>
            <span className="palette" aria-hidden="true">
              {palette.colors.slice(0, 6).map((c) => (
                <i key={c} style={{ background: c }} />
              ))}
            </span>
            {palette.name}
          </button>
        ))}
      </div>
      <h3>Proportions</h3>
      <Slider
        label="Traits"
        unit="%"
        min={40}
        max={250}
        step={5}
        value={Math.round((part.traits ?? 1) * 100)}
        onChange={(v) => set({ traits: v / 100 }, "traits")}
      />
      <Slider
        label="Taille du texte"
        unit="%"
        min={70}
        max={150}
        step={5}
        value={Math.round((part.texte ?? 1) * 100)}
        onChange={(v) => set({ texte: v / 100 }, "texte")}
      />
      <Slider
        label="Hauteur"
        unit="mm"
        min={25}
        max={170}
        step={1}
        value={Math.round((part.hauteur ?? preview.hauteur) * 25.4)}
        onChange={(v) => set({ hauteur: v / 25.4 }, "hauteur")}
      />
      <Choice
        label="Police"
        value={part.police ?? null}
        options={[
          { value: "sans", label: "Sans empattement" },
          { value: "serif", label: "Times" },
        ]}
        onChange={(police) => set({ police })}
      />
    </>
  );
}

function PresetIcon({ preset }: { preset: AxesPreset }) {
  const { grille, grille_trait, cadre } = preset.axes;
  const dash = grille_trait === ":" ? "1.5 1.5" : undefined;
  const grid = { stroke: "currentColor", strokeWidth: 0.7, opacity: 0.3, strokeDasharray: dash };
  return (
    <svg viewBox="0 0 60 38" aria-hidden="true">
      {(grille === "y" || grille === "xy") &&
        [10, 18, 26].map((y) => <line key={y} x1="6" x2="56" y1={y} y2={y} {...grid} />)}
      {grille === "xy" &&
        [18, 31, 44].map((x) => <line key={x} x1={x} x2={x} y1="4" y2="33" {...grid} />)}
      {cadre !== "sans" && <path d="M6 4V33H56" fill="none" stroke="currentColor" />}
      {cadre === "ferme" && <path d="M6 4H56V33" fill="none" stroke="currentColor" />}
      <path d="M9 29C22 27 30 12 53 9" fill="none" stroke="#2f6db5" strokeWidth="1.8" />
      <path d="M9 31C26 30 36 24 53 20" fill="none" stroke="#f08a3e" strokeWidth="1.8" />
    </svg>
  );
}

/** Valeur commune aux éléments, ou null s'ils diffèrent. */
function shared<K extends keyof FigureElement>(elements: FigureElement[], key: K) {
  const values = new Set(elements.map((e) => e[key]).filter((v) => v !== undefined && v !== null));
  return values.size === 1 ? ([...values][0] as NonNullable<FigureElement[K]>) : null;
}

function first(elements: FigureElement[], key: "epaisseur" | "taille" | "opacite") {
  return elements.map((e) => e[key]).find((v) => typeof v === "number") as number | undefined;
}

const GENRES: Partial<Record<FigureElement["genre"], string>> = {
  courbe: "cette courbe",
  points: "ces points",
  bande: "cette bande",
  barres: "ces barres",
  forme: "cette forme",
  repere: "ce repère",
};

function Traces({ preview, style, change, selected, onSelect }: SectionProps) {
  const element = preview.elements.find((e) => e.id === selected);
  const clicked = element && element.genre !== "texte" && element.genre !== "legende" ? element : null;
  const [chosen, setChosen] = useState("");
  const [alone, setAlone] = useState(false);
  useEffect(() => {
    setAlone(Boolean(selected && style.elements?.[selected]));
    if (clicked?.series[0]) setChosen(clicked.series[0]);
    // seulement quand la sélection change, pas à chaque retouche
  }, [selected]); // eslint-disable-line react-hooks/exhaustive-deps

  const maps = preview.elements.filter((e) => e.genre === "carte");
  const key = preview.series.some((s) => s.cle === chosen) ? chosen : preview.series[0]?.cle;
  const single = clicked && (alone || clicked.genre === "carte") ? clicked : null;
  const members = single
    ? [single]
    : preview.elements.filter((e) => e.genre !== "texte" && key && e.series.includes(key));
  const trace = (single ? style.elements?.[single.id] : key && style.series?.[key]) || {};

  const set = (next: Trace, merge?: string) => {
    const scope = single ? "elements" : "series";
    const id = single ? single.id : key;
    if (!id) return;
    const part = { ...style[scope], [id]: { ...trace, ...next } };
    change({ ...style, [scope]: part }, merge && `${merge} ${id}`);
  };
  const reset = () => {
    const scope = single ? "elements" : "series";
    const { [single ? single.id : (key ?? "")]: _removed, ...rest } = style[scope] ?? {};
    change({ ...style, [scope]: rest });
  };

  const lines = members.filter((e) => typeof e.epaisseur === "number");
  const markers = members.filter((e) => e.marqueur !== undefined);
  const marked = markers.filter((e) => e.marqueur !== "aucun");
  const bands = members.filter((e) => e.genre === "bande");
  const solid = members.filter((e) => e.genre !== "bande" && e.opacite !== undefined);
  const color = trace.couleur ?? members.find((e) => e.genre !== "repere")?.couleur ?? members[0]?.couleur;

  return (
    <>
      <ul className="series-list">
        {preview.series.map(({ cle, nom }) => (
          <li key={cle}>
            <button
              aria-pressed={!single && cle === key}
              onClick={() => {
                onSelect("");
                setAlone(false);
                setChosen(cle);
              }}
            >
              <i style={{ background: style.series?.[cle]?.couleur ?? cle }} />
              {nom}
            </button>
          </li>
        ))}
        {maps.map((e, i) => (
          <li key={e.id}>
            <button aria-pressed={single?.id === e.id} onClick={() => onSelect(e.id)}>
              Carte de couleurs{maps.length > 1 && ` ${i + 1}`}
            </button>
          </li>
        ))}
      </ul>
      {clicked && clicked.genre !== "carte" && (
        <Choice
          label="Appliquer à"
          value={alone ? "seul" : "serie"}
          options={[
            { value: "serie", label: "toute la série" },
            { value: "seul", label: GENRES[clicked.genre] ?? "cet élément" },
          ]}
          onChange={(v) => setAlone(v === "seul")}
        />
      )}
      {single?.genre === "carte" ? (
        <Field label="Dégradé">
          <select
            value={trace.palette ?? single.palette}
            aria-label="Dégradé"
            onChange={(e) => set({ palette: e.target.value })}
          >
            {[...new Set([...(single.palette ? [single.palette] : []), ...COLORMAPS])].map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </Field>
      ) : (
        members.length > 0 && (
          <>
            {color && (
              <ColorField label="Couleur" value={color} onChange={(couleur) => set({ couleur }, "couleur")} />
            )}
            {lines.length > 0 && (
              <>
                <Choice
                  label="Trait"
                  value={trace.trait ?? ((shared(lines, "trait") || null) as LineStyle | null)}
                  options={LINE_OPTIONS}
                  onChange={(trait) => set({ trait })}
                />
                <Slider
                  label="Épaisseur"
                  unit="pt"
                  min={0.2}
                  max={5}
                  step={0.1}
                  value={trace.epaisseur ?? first(lines, "epaisseur") ?? 1}
                  onChange={(epaisseur) => set({ epaisseur }, "epaisseur")}
                />
              </>
            )}
            {markers.length > 0 && (
              <Choice
                label="Marqueur"
                value={trace.marqueur ?? ((shared(markers, "marqueur") || null) as Marker | null)}
                options={lines.length > 0 ? MARKER_OPTIONS : MARKER_OPTIONS.slice(1)}
                onChange={(marqueur) => set({ marqueur })}
              />
            )}
            {marked.length > 0 && (
              <Slider
                label="Taille des marqueurs"
                unit="pt"
                min={1}
                max={12}
                step={0.5}
                value={trace.taille ?? first(marked, "taille") ?? 4}
                onChange={(taille) => set({ taille }, "taille")}
              />
            )}
            {solid.length > 0 && (
              <Slider
                label="Opacité"
                unit="%"
                min={10}
                max={100}
                step={5}
                value={Math.round((trace.opacite ?? first(solid, "opacite") ?? 1) * 100)}
                onChange={(v) => set({ opacite: v / 100 }, "opacite")}
              />
            )}
            {bands.length > 0 && (
              <Slider
                label="Opacité de la bande"
                unit="%"
                min={5}
                max={100}
                step={5}
                value={Math.round((trace.remplissage ?? first(bands, "opacite") ?? 0.2) * 100)}
                onChange={(v) => set({ remplissage: v / 100 }, "remplissage")}
              />
            )}
          </>
        )
      )}
      <Reset shown={Object.keys(trace).length > 0} onClick={reset} />
    </>
  );
}

function Axes({ preview, style, change }: SectionProps) {
  if (!preview.axes) return <p className="hint">Cette figure n'a pas d'axes.</p>;
  const now = { ...preview.axes, ...style.axes };
  const set = (next: typeof style.axes, merge?: string) =>
    change({ ...style, axes: { ...style.axes, ...next } }, merge);
  return (
    <>
      <Choice
        label="Grille"
        value={now.grille}
        options={[
          { value: "aucune", label: "Aucune", icon: <GridIcon lines="" /> },
          { value: "y", label: "Horizontale", icon: <GridIcon lines="y" /> },
          { value: "x", label: "Verticale", icon: <GridIcon lines="x" /> },
          { value: "xy", label: "Les deux", icon: <GridIcon lines="xy" /> },
        ]}
        onChange={(grille) => set({ grille })}
      />
      {now.grille !== "aucune" && (
        <>
          <Choice
            label="Trait de la grille"
            value={now.grille_trait}
            options={LINE_OPTIONS}
            onChange={(grille_trait) => set({ grille_trait })}
          />
          <GreySlider
            label="Gris de la grille"
            value={now.grille_couleur}
            onChange={(grille_couleur) => set({ grille_couleur }, "gris-grille")}
          />
          <Slider
            label="Épaisseur de la grille"
            unit="pt"
            min={0.1}
            max={2}
            step={0.1}
            value={now.grille_epaisseur}
            onChange={(grille_epaisseur) => set({ grille_epaisseur }, "ep-grille")}
          />
        </>
      )}
      <Choice
        label="Cadre"
        value={now.cadre}
        options={[
          { value: "ouvert", label: "Ouvert" },
          { value: "ferme", label: "Fermé" },
          { value: "sans", label: "Sans" },
        ]}
        onChange={(cadre) => set({ cadre })}
      />
      <Choice
        label="Graduations"
        value={now.graduations}
        options={[
          { value: "dehors", label: "Dehors" },
          { value: "dedans", label: "Dedans" },
          { value: "aucune", label: "Aucune" },
        ]}
        onChange={(graduations) => set({ graduations })}
      />
      <GreySlider
        label="Gris des axes"
        value={now.couleur}
        onChange={(couleur) => set({ couleur }, "gris-axes")}
      />
      <Slider
        label="Épaisseur des axes"
        unit="pt"
        min={0.2}
        max={3}
        step={0.1}
        value={now.epaisseur}
        onChange={(epaisseur) => set({ epaisseur }, "ep-axes")}
      />
      <Reset
        shown={Object.keys(style.axes ?? {}).length > 0}
        onClick={() => change({ ...style, axes: {} })}
      />
    </>
  );
}

/** Du noir (100 %) au presque blanc (5 %). */
function GreySlider(props: { label: string; value: string; onChange: (hex: string) => void }) {
  const channels = [1, 3, 5].map((i) => parseInt(props.value.slice(i, i + 2), 16));
  const level = channels.reduce((a, b) => a + b, 0) / 3;
  return (
    <Slider
      label={props.label}
      unit="%"
      min={5}
      max={100}
      step={5}
      value={Math.round(((255 - level) / 255) * 100)}
      onChange={(v) => {
        const grey = Math.round(255 - (v / 100) * 255).toString(16).padStart(2, "0");
        props.onChange(`#${grey}${grey}${grey}`);
      }}
    />
  );
}

function Legend({ preview, style, change, selected, onSelect }: SectionProps) {
  const described = preview.legendes.find((l) => l.id === selected) ?? preview.legendes[0];
  if (!described) return <p className="hint">Cette figure n'a pas de légende.</p>;
  const { id } = described;
  const part = style.legendes?.[id] ?? {};
  const now = { ...described, ...part };
  const set = (next: LegendPart, merge?: string) =>
    change(
      { ...style, legendes: { ...style.legendes, [id]: { ...part, ...next } } },
      merge && `${merge} ${id}`,
    );
  const names = (legend: string) =>
    preview.elements
      .filter((e) => e.id.startsWith(`${legend}.texte`))
      .slice(0, 2)
      .map((e) => e.texte)
      .join(", ");
  return (
    <>
      {preview.legendes.length > 1 && (
        <ul className="series-list">
          {preview.legendes.map((l) => (
            <li key={l.id}>
              <button aria-pressed={l.id === id} onClick={() => onSelect(l.id)}>
                {names(l.id)}…
              </button>
            </li>
          ))}
        </ul>
      )}
      <Toggle label="Afficher la légende" checked={now.visible} onChange={(visible) => set({ visible })} />
      {now.visible && (
        <>
          <Toggle label="Entourer d'un cadre" checked={now.cadre} onChange={(cadre) => set({ cadre })} />
          {described.entrees > 1 && (
            <Slider
              label="Colonnes"
              min={1}
              max={Math.min(described.entrees, 12)}
              step={1}
              value={now.colonnes}
              onChange={(colonnes) => set({ colonnes }, "colonnes")}
            />
          )}
          <p className="hint">Fais-la glisser sur la figure pour la déplacer.</p>
          {part.position && (
            <button onClick={() => set({ position: undefined })}>Remettre à sa place</button>
          )}
        </>
      )}
      <Reset
        shown={Object.keys(part).length > 0}
        onClick={() => {
          const { [id]: _removed, ...rest } = style.legendes ?? {};
          change({ ...style, legendes: rest });
        }}
      />
    </>
  );
}

function Texts({ preview, style, change, selected, onSelect }: SectionProps) {
  const texts = preview.elements.filter((e) => e.genre === "texte");
  const element = texts.find((e) => e.id === selected);
  if (!element) {
    return (
      <>
        <p className="hint">Clique sur un texte de la figure, ou choisis-le ici.</p>
        <ul className="text-list">
          {texts.map((e) => (
            <li key={e.id}>
              <button onClick={() => onSelect(e.id)}>
                <span>{e.texte}</span>
                <small>{e.role}</small>
              </button>
            </li>
          ))}
        </ul>
      </>
    );
  }
  return <TextEditor key={element.id} {...{ element, style, change, onSelect }} />;
}

interface TextEditorProps {
  element: FigureElement;
  style: Style;
  change: StyleEditor["change"];
  onSelect: (id: string) => void;
}

function TextEditor({ element, style, change, onSelect }: TextEditorProps) {
  const part = style.textes?.[element.id] ?? {};
  const [typed, setTyped] = useState(element.texte ?? "");
  const stored = part.texte ?? element.texte ?? "";
  useEffect(() => setTyped(stored), [stored]);
  const set = (next: TextPart, merge?: string) =>
    change(
      { ...style, textes: { ...style.textes, [element.id]: { ...part, ...next } } },
      merge && `${merge} ${element.id}`,
    );
  const commit = () => {
    if (typed.trim() && typed !== stored) set({ texte: typed });
    else setTyped(stored);
  };
  const inLegend = element.id.startsWith("legende");
  return (
    <>
      <button className="link" onClick={() => onSelect("")}>
        Tous les textes
      </button>
      <label className="text-edit">
        {element.role}
        <textarea
          rows={2}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              commit();
            }
          }}
        />
      </label>
      <p className="hint">Entrée pour valider. Les formules s'écrivent entre dollars, ex. $x^2$.</p>
      <Slider
        label="Taille"
        unit="pt"
        min={4}
        max={16}
        step={0.5}
        value={part.taille ?? element.taille ?? 8}
        onChange={(taille) => set({ taille }, "taille")}
      />
      <div className="toggles">
        <Toggle
          label="Gras"
          checked={part.gras ?? element.gras ?? false}
          onChange={(gras) => set({ gras })}
        />
        <Toggle
          label="Italique"
          checked={part.italique ?? element.italique ?? false}
          onChange={(italique) => set({ italique })}
        />
      </div>
      <ColorField
        label="Couleur"
        value={part.couleur ?? element.couleur ?? "#1a1a1a"}
        onChange={(couleur) => set({ couleur }, "couleur")}
      />
      {!inLegend && <p className="hint">Fais-le glisser sur la figure pour le déplacer.</p>}
      {part.decalage && (
        <button onClick={() => set({ decalage: undefined })}>Remettre à sa place</button>
      )}
      <Reset
        shown={Object.keys(part).length > 0}
        onClick={() => {
          const { [element.id]: _removed, ...rest } = style.textes ?? {};
          change({ ...style, textes: rest });
        }}
      />
    </>
  );
}

function Reset({ shown, onClick }: { shown: boolean; onClick: () => void }) {
  if (!shown) return null;
  return (
    <button className="quiet reset" onClick={onClick}>
      Remettre d'origine
    </button>
  );
}
