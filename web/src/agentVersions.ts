import { useCallback, useMemo, useRef, useState } from "react";
import { api, type Versions } from "./api";

export interface AgentVersions {
  of: (provider: string) => Versions | undefined;
  updating: (provider: string) => boolean;
  ask: (provider: string) => void;
  /** Resolves when the agent has finished to update itself. */
  update: (provider: string) => Promise<void>;
}

/** Versions of the agents. Kept above the settings, which the user may close during an update. */
export function useAgentVersions(): AgentVersions {
  const [found, setFound] = useState<Record<string, Versions>>({});
  const [busy, setBusy] = useState<ReadonlySet<string>>(new Set());
  const known = useRef(new Set<string>());

  const ask = useCallback((id: string) => {
    known.current.add(id);
    api.versions(id).then(
      (versions) => setFound((all) => ({ ...all, [id]: versions })),
      () => undefined, // without an answer, no update is offered
    );
  }, []);
  const update = useCallback(
    async (id: string) => {
      setBusy((all) => new Set(all).add(id));
      try {
        await api.updateAgent(id);
      } finally {
        setBusy((all) => new Set([...all].filter((other) => other !== id)));
        known.current.forEach(ask); // two accounts may share the same command
      }
    },
    [ask],
  );
  return useMemo(
    () => ({ of: (id) => found[id], updating: (id) => busy.has(id), ask, update }),
    [found, busy, ask, update],
  );
}
