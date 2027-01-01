import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  type Dispatch,
  type SetStateAction,
} from "react";
import type { Updates } from "./desktop";
import { api, message, type AppState, type Catalog, type GivenFile, type Project, type Settings } from "./api";

export type Section = "general" | "appearance" | "styles" | "documents" | "latex" | "providers" | "voice" | "about";

export interface Question {
  title: string;
  text: string;
  action: string;
  danger?: boolean;
}

/** What every screen can use. */
export interface Shared {
  state: AppState;
  /** Read the state again, after a change of the figure styles. */
  reload: () => Promise<void>;
  settings: Settings;
  setSettings: Dispatch<SetStateAction<Settings | null>>;
  configure: (section?: Section) => void;
  projects: Project[];
  /** Project on the screen, or "". */
  current: string;
  /** Let the user add a folder to a project. */
  addFolder: (project: Project) => void;
  /** Send a first message to the agent, in a new conversation that is then shown. */
  start: (project: string, text: string, files: GivenFile[], document?: string) => Promise<void>;
  catalogs: Catalogs;
  /** Null in a web browser. */
  updates: Updates | null;
  /** Ask before an action. Resolves to false if the user gives up. */
  confirm: (question: Question) => Promise<boolean>;
  /** Show an error for a few seconds. */
  report: (error: unknown) => void;
}

export const SharedContext = createContext<Shared | null>(null);

export function useShared() {
  const shared = useContext(SharedContext);
  if (!shared) throw new Error("outside of the application");
  return shared;
}

export interface Listed {
  catalog?: Catalog;
  error?: string;
  loading: boolean;
}

export interface Catalogs {
  of: (provider: string) => Listed | undefined;
  load: (provider: string, refresh?: boolean) => void;
  forget: (provider: string) => void;
}

/** Models of the providers, asked once each. */
export function useCatalogs(): Catalogs {
  const [lists, setLists] = useState<Record<string, Listed>>({});
  const asked = useRef(new Set<string>());

  const load = useCallback((id: string, refresh = false) => {
    if (!id || (asked.current.has(id) && !refresh)) return;
    asked.current.add(id);
    const set = (next: Listed) => setLists((all) => ({ ...all, [id]: next }));
    setLists((all) => ({ ...all, [id]: { ...all[id], loading: true } }));
    api.catalog(id, refresh).then(
      (catalog) => set({ catalog, loading: false }),
      (e) => {
        asked.current.delete(id);
        set({ error: message(e), loading: false });
      },
    );
  }, []);
  const forget = useCallback((id: string) => {
    asked.current.delete(id);
    setLists(({ [id]: _, ...others }) => others);
  }, []);
  return { of: (id) => lists[id], load, forget };
}
