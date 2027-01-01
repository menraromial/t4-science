import { Check, ChevronRight, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api as application, message, type DiagramModel, type ProjectApi } from "./api";
import { plainText } from "./diagram";
import { t, type TextKey } from "./i18n";
import { useShared } from "./shared";
import { IconButton, Modal, Spinner } from "./ui";

const NAMES: Record<string, TextKey> = {
  "diagram-start": "Blocks and arrows",
  "diagram-architecture": "Architecture of a system",
  "diagram-hardware": "Hardware",
  "diagram-layers": "Layers of a network",
  "diagram-pipeline": "Pipeline in panels",
  "diagram-sequence": "Protocol",
  "diagram-timeline": "Schedule",
};
const nameOf = ({ id, name }: DiagramModel) => name || (NAMES[id] ? t(NAMES[id]!) : id);

interface Props {
  api: ProjectApi;
  onCreated: (name: string) => void;
  onClose: () => void;
}

/** New diagram: described to the agent, who chooses its form, or drawn by hand from a model. */
export function DiagramDialog({ api, onCreated, onClose }: Props) {
  const { start, report, confirm } = useShared();
  const [models, setModels] = useState<DiagramModel[] | null>(null);
  const [wish, setWish] = useState("");
  const [chosen, setChosen] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = () => application.diagrams().then(setModels, (e) => setError(message(e)));
  useEffect(() => void load(), []);

  const model = models?.find(({ id }) => id === chosen);
  const ask = async () => {
    if (!wish.trim()) return setError(t("Describe what the diagram must show."));
    onClose();
    const text = [
      t("Draw a diagram:"),
      wish.trim(),
      name.trim() && t("Name it {name}.", { name: name.trim() }),
      model && t("Start from the model {name}.", { name: model.id }),
    ];
    await start(api.id, text.filter(Boolean).join("\n\n"), []).catch(report);
  };
  const create = async () => {
    setBusy(true);
    setError("");
    try {
      const made = await api.createDiagram(name.trim() || plainText(wish).slice(0, 40), chosen || "diagram-start");
      if (made.ok) return onCreated(made.name);
      setError(made.output);
    } catch (e) {
      setError(message(e));
    }
    setBusy(false);
  };
  const remove = async (gone: DiagramModel) => {
    const yes = await confirm({
      title: t("Delete the model {name}?", { name: gone.name }),
      text: t("The diagrams made from it stay as they are."),
      action: t("Delete"),
      danger: true,
    });
    if (!yes) return;
    if (chosen === gone.id) setChosen("");
    await application.removeDiagramModel(gone.id).then(load, (e) => setError(message(e)));
  };

  return (
    <Modal title={t("New diagram")} className="new-document" onClose={onClose}>
      <form
        className="dialog-body form"
        onSubmit={(e) => {
          e.preventDefault();
          void ask();
        }}
      >
        <label>
          <span>{t("What must it show?")}</span>
          <textarea
            data-first
            rows={5}
            maxLength={8000}
            value={wish}
            placeholder={t("e.g. a client sends requests to a scheduler, which looks up a cache, asks a predictor for the cost, then chooses a worker")}
            onChange={(e) => setWish(e.target.value)}
          />
        </label>
        <p className="hint">
          {t("The agent chooses the form that suits it, or looks for another one. You then move, connect and change the blocks on the image yourself, without the agent.")}
        </p>
        <label>
          <span>{t("Name (optional)")}</span>
          <input maxLength={60} value={name} placeholder={t("e.g. architecture")} onChange={(e) => setName(e.target.value)} />
        </label>
        <details className="diagram-models">
          <summary>
            <ChevronRight className="chevron" size={14} aria-hidden="true" />
            {model ? t("Start from: {name}", { name: nameOf(model) }) : t("Start from a model (optional)")}
          </summary>
          {models ? (
            <ul className="diagram-cards">
              {models.map((one) => (
                <li key={one.id}>
                  <button
                    type="button"
                    className="style-card"
                    title={one.description}
                    aria-pressed={one.id === chosen}
                    onClick={() => setChosen(one.id === chosen ? "" : one.id)}
                  >
                    <span className="style-picture">
                      <img src={application.diagramPicture(one.id)} alt="" loading="lazy" />
                    </span>
                    <span className="style-name">
                      {one.id === chosen && <Check size={14} aria-hidden="true" />}
                      {nameOf(one)}
                    </span>
                  </button>
                  {one.own && <IconButton icon={Trash2} size={14} className="remove" label={t("Delete this model")} onClick={() => void remove(one)} />}
                </li>
              ))}
            </ul>
          ) : (
            !error && <div className="skeleton tall" />
          )}
        </details>
        {error && <p className="error-text" role="alert">{error}</p>}
        <div className="dialog-foot">
          {busy && <Spinner />}
          <span className="space" />
          <button type="button" className="button" disabled={busy} onClick={() => void create()}>
            {model ? t("Open this model without the agent") : t("Draw it by hand")}
          </button>
          <button className="button primary" disabled={busy}>
            <Sparkles size={15} aria-hidden="true" />
            {t("Ask the agent")}
          </button>
        </div>
      </form>
    </Modal>
  );
}

interface KeepProps {
  api: ProjectApi;
  figure: string;
  onClose: () => void;
}

/** Keep a diagram to draw others from it. */
export function KeepModelDialog({ api, figure, onClose }: KeepProps) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const keep = async () => {
    if (!name.trim()) return setError(t("Give a name to this model."));
    setBusy(true);
    try {
      await api.keepModel(figure, name, description);
      onClose();
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  };
  return (
    <Modal title={t("Keep {name} as a model", { name: figure })} onClose={onClose}>
      <form
        className="dialog-body form"
        onSubmit={(e) => {
          e.preventDefault();
          void keep();
        }}
      >
        <p className="hint">{t("You and the agent can start from it in all your projects. A model that has the same name is replaced.")}</p>
        <label>
          <span>{t("Name")}</span>
          <input data-first maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label>
          <span>{t("When to use it (optional)")}</span>
          <input maxLength={500} value={description} placeholder={t("e.g. a loop that measures, decides and acts")} onChange={(e) => setDescription(e.target.value)} />
        </label>
        {error && <p className="error-text" role="alert">{error}</p>}
        <div className="dialog-foot">
          {busy && <Spinner />}
          <span className="space" />
          <button type="button" className="button" onClick={onClose}>
            {t("Cancel")}
          </button>
          <button className="button primary" disabled={busy}>
            {t("Keep this model")}
          </button>
        </div>
      </form>
    </Modal>
  );
}
