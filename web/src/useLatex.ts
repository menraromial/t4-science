import { useCallback, useEffect, useState } from "react";
import { api, message, type LatexState } from "./api";

/** LaTeX compilers of this machine, read again while one is downloaded. */
export function useLatex() {
  const [state, setState] = useState<LatexState | null>(null);
  const [error, setError] = useState("");
  const read = useCallback(
    () => api.latex().then(setState, (e) => setError(message(e))),
    [],
  );
  useEffect(() => void read(), [read]);
  const download = state?.tectonic?.download;
  const loading = Boolean(download && !download.error);
  useEffect(() => {
    if (!loading) return;
    const timer = window.setInterval(() => void read(), 500);
    return () => window.clearInterval(timer);
  }, [loading, read]);
  /** Do something, then read the state again. */
  const act = (action: Promise<void>) =>
    action.then(() => setError(""), (e) => setError(message(e))).then(read);
  return { state, error, loading, read, act };
}
