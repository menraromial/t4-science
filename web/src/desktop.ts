import { useEffect, useMemo, useState } from "react";
import { remember, remembered } from "./remember";

export interface UpdateState {
  status: "none" | "checking" | "available" | "downloading" | "ready" | "installing";
  version: string;
  /** Size of the package, in bytes. */
  size: number;
  percent: number;
  /** Last action that did not work. */
  failed: "" | "check" | "download" | "install";
}

/** Given by `desktop/preload.js`. A web browser does not have it. */
interface DesktopWindow {
  updates: () => Promise<UpdateState | null>;
  onUpdates: (listener: (state: UpdateState) => void) => () => void;
  checkUpdates: () => Promise<void>;
  downloadUpdate: () => Promise<void>;
  installUpdate: () => Promise<void>;
}

const desktop = (window as { t4desktop?: DesktopWindow }).t4desktop;

export interface Updates extends UpdateState {
  /** The user does not want this version. */
  skipped: boolean;
  check: () => void;
  download: () => void;
  install: () => void;
  skip: () => void;
}

/** Updates of the desktop application, or null when it cannot update itself. */
export function useUpdates(): Updates | null {
  const [state, setState] = useState<UpdateState | null>(null);
  const [skipped, setSkipped] = useState(remembered("skipped-update"));
  useEffect(() => {
    if (!desktop) return;
    desktop.updates().then(setState, () => undefined);
    return desktop.onUpdates(setState);
  }, []);
  return useMemo(() => {
    if (!desktop || !state) return null;
    const keep = (version: string) => {
      remember("skipped-update", version);
      setSkipped(version);
    };
    return {
      ...state,
      skipped: state.version !== "" && state.version === skipped,
      check: () => void desktop.checkUpdates(),
      download: () => {
        keep("");
        void desktop.downloadUpdate();
      },
      install: () => void desktop.installUpdate(),
      skip: () => keep(state.version),
    };
  }, [state, skipped]);
}
