import { Check, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { t } from "./i18n";
import { record, type Recording } from "./microphone";
import { useShared } from "./shared";
import { IconButton, Spinner } from "./ui";

const BARS = 96;
const MAX_SECONDS = 590; // a little under the limit of the server

interface Props {
  onText: (text: string) => void;
  onCancel: () => void;
}

/** Recording in progress, in place of the buttons of the message box. */
export function Dictation({ onText, onCancel }: Props) {
  const { report } = useShared();
  const [stage, setStage] = useState<"waiting" | "recording" | "writing">("waiting");
  const [levels, setLevels] = useState<number[]>([]);
  const [seconds, setSeconds] = useState(0);
  const recording = useRef<Recording | null>(null);
  const shown = useRef(true);
  const calls = useRef({ onText, onCancel, report });
  calls.current = { onText, onCancel, report };

  useEffect(() => {
    shown.current = true;
    let current = true;
    record((level) => setLevels((before) => [...before.slice(1 - BARS), level])).then(
      (started) => {
        if (!current) return started.cancel();
        recording.current = started;
        setStage("recording");
      },
      (e) => {
        if (!current) return;
        calls.current.report(e);
        calls.current.onCancel();
      },
    );
    return () => {
      current = false;
      shown.current = false;
      recording.current?.cancel();
      recording.current = null;
    };
  }, []);

  const finish = useCallback(async () => {
    const done = recording.current;
    if (!done) return;
    recording.current = null;
    setStage("writing");
    try {
      const { text } = await api.transcribe(await done.finish());
      if (shown.current) calls.current.onText(text);
    } catch (e) {
      calls.current.report(e);
      if (shown.current) calls.current.onCancel();
    }
  }, []);

  useEffect(() => {
    if (stage !== "recording") return;
    const start = Date.now();
    const timer = window.setInterval(() => {
      const elapsed = Math.floor((Date.now() - start) / 1000);
      setSeconds(elapsed);
      if (elapsed >= MAX_SECONDS) void finish();
    }, 250);
    return () => window.clearInterval(timer);
  }, [stage, finish]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") calls.current.onCancel();
      else if (e.key === "Enter" && !e.shiftKey) void finish();
      else return;
      e.preventDefault();
      e.stopPropagation();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [finish]);

  return (
    <div className="composer-bar dictation">
      <IconButton icon={X} label={t("Give up (Escape)")} onClick={onCancel} />
      {stage === "writing" ? (
        <span className="dictation-text" role="status">
          <Spinner />
          {t("Writing what you said…")}
        </span>
      ) : (
        <>
          <span className="visually-hidden" role="status">
            {stage === "recording" ? t("Recording") : t("Waiting for the microphone…")}
          </span>
          <div className="wave" aria-hidden="true">
            {Array.from({ length: BARS }, (_, i) => levels[levels.length - BARS + i] ?? 0).map((level, i) => (
              <i key={i} style={{ transform: `scaleY(${Math.max(0.08, level)})` }} />
            ))}
          </div>
          <time>
            {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
          </time>
        </>
      )}
      <IconButton
        className="send"
        icon={Check}
        label={t("Insert the text (Enter)")}
        disabled={stage !== "recording"}
        onClick={() => void finish()}
      />
    </div>
  );
}
