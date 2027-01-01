import { useEffect, useRef, useState } from "react";
import { api, message, type ChatItem, type ChatUpdate, type Project } from "./api";
import { RichText } from "./RichText";

interface Props {
  project: Project;
  figure: string;
  draft: string;
  onDraft: (text: string) => void;
  onFigure: (name: string) => void;
  hidden: boolean;
  onRunning: (running: boolean) => void;
}

const TOOLS: Record<string, string> = {
  lister_fichiers: "Regarde les fichiers",
  decrire_donnees: "Décrit",
  voir_extrait: "Lit un extrait de",
  aide_kit: "Consulte le kit de figures",
  lire_modele: "Étudie le modèle",
  lister_figures: "Liste les figures",
  lire_figure: "Relit",
  ecrire_figure: "Produit",
  expliquer_figure: "Explique",
  voir_figure: "Observe",
};

/** Outils après lesquels la figure affichée doit être relue. */
const CHANGES = new Set(["ecrire_figure", "expliquer_figure"]);

export function Chat({ project, figure, draft, onDraft, onFigure, hidden, onRunning }: Props) {
  const [items, setItems] = useState<ChatItem[]>([]);
  const [running, setRunning] = useState(false);
  const [connected, setConnected] = useState(true);
  const [attach, setAttach] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);

  useEffect(() => {
    const source = new EventSource("/api/chat/events");
    let first = true;
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    source.onmessage = (event) => {
      const update = JSON.parse(event.data) as ChatUpdate;
      setItems((previous) => {
        const next = previous.slice(0, update.count);
        for (const item of update.items) next[item.index] = item;
        return next;
      });
      setRunning(update.running);
      onRunning(update.running);
      const produced = update.items.filter(
        (i) => CHANGES.has(i.tool) && i.status !== "en_cours",
      );
      const last = produced[produced.length - 1];
      if (last && !first) onFigure(last.figure);
      first = false;
    };
    return () => source.close();
  }, [onFigure, onRunning]);

  useEffect(() => {
    if (pinned.current) log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [items, running, hidden]);

  useEffect(() => {
    if (draft && !hidden) input.current?.focus();
  }, [draft, hidden]);

  const send = async () => {
    if (!draft.trim() || running) return;
    setError("");
    pinned.current = true;
    try {
      await api.send(draft, figure, attach && Boolean(figure));
      onDraft("");
      setAttach(false);
    } catch (e) {
      setError(message(e));
    }
  };
  const act = (action: () => Promise<void>) => action().catch((e) => setError(message(e)));

  return (
    <div className="chat" hidden={hidden}>
      {items.length > 0 && (
        <button className="quiet new-chat" onClick={() => act(api.reset)}>
          Nouvelle conversation
        </button>
      )}
      <div
        className="log"
        ref={log}
        onScroll={(e) => {
          const box = e.currentTarget;
          pinned.current = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
        }}
      >
        {items.length === 0 && (
          <p className="hint">
            Décris la figure ou l'analyse que tu veux. L'agent écrit le script, le lance et corrige
            les défauts de mise en page.
          </p>
        )}
        {items.map((item) => (
          <Entry key={item.index} item={item} onFigure={onFigure} />
        ))}
        {running && <p className="working">Travaille…</p>}
      </div>
      {!connected && <p className="error-text">Liaison perdue, nouvel essai en cours.</p>}
      {error && <p className="error-text" role="alert">{error}</p>}
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        <textarea
          ref={input}
          aria-label="Demande à l'agent"
          placeholder={figure ? `Modifier ${figure}, ou demander autre chose` : "Demander une figure"}
          rows={3}
          value={draft}
          onChange={(e) => onDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void send();
            }
          }}
        />
        <div className="composer-bar">
          {figure && project.mode === "protege" && (
            <label className="check" title="L'image part chez le fournisseur de l'agent.">
              <input
                type="checkbox"
                checked={attach}
                onChange={(e) => setAttach(e.target.checked)}
              />
              Montrer la figure à l'agent
            </label>
          )}
          {running ? (
            <button type="button" onClick={() => act(api.stop)}>
              Arrêter
            </button>
          ) : (
            <button className="primary" disabled={!draft.trim()}>
              Envoyer
            </button>
          )}
        </div>
      </form>
    </div>
  );
}

function Entry({ item, onFigure }: { item: ChatItem; onFigure: (name: string) => void }) {
  if (item.role === "user") return <p className="from-user">{item.text}</p>;
  if (item.role === "error") return <p className="error-text">{item.text}</p>;
  if (item.role === "tool") {
    const label = `${TOOLS[item.tool] ?? item.tool} ${item.text}`.trim();
    return (
      <p className="tool" data-status={item.status}>
        {item.figure && item.status === "ok" ? (
          <button className="link" onClick={() => onFigure(item.figure)}>
            {label}
          </button>
        ) : (
          label
        )}
        {item.status === "echec" && " (échec)"}
      </p>
    );
  }
  if (!item.text) return null;
  return <RichText text={item.text} />;
}
