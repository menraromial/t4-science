import { ArrowUp, Image, Mic, Square } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api, type Choice } from "./api";
import { AttachmentList, FilePicker, useFiles, type Attachment } from "./Attachments";
import { Dictation } from "./Dictation";
import { t } from "./i18n";
import { EffortPicker, ModelPicker } from "./ModelPicker";
import { useShared } from "./shared";
import { IconButton } from "./ui";

interface Props {
  text: string;
  onText: (change: (now: string) => string) => void;
  files: Attachment[];
  onFiles: (change: (now: Attachment[]) => Attachment[]) => void;
  /** The box takes the focus each time this number changes. */
  focus: number;
  choice: Choice;
  onChoice: (choice: Choice) => void;
  running: boolean;
  /** Figure or document on the screen. */
  shown: string;
  attachable: boolean;
  /** Button shown first in the bar. */
  before?: ReactNode;
  placeholder?: string;
  onSend: (attach: boolean) => Promise<void>;
  onStop: () => void;
}

/** Message box, with who answers, how hard it thinks, the figure and the voice. */
export function Composer(props: Props) {
  const { text, onText, files, onFiles, focus, choice, onChoice, running, shown, attachable, onSend, onStop } = props;
  const usual = shown ? t("Change {figure}, or ask for something else", { figure: shown }) : t("Ask for a figure");
  const { settings, configure, report } = useShared();
  const [attach, setAttach] = useState(false);
  const [sending, setSending] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const { add, zone } = useFiles({ files, onFiles, onError: report });
  const ready = text.trim() !== "" && !running && !sending && choice.provider !== "";

  useEffect(() => {
    if (speaking) return;
    const box = input.current;
    box?.focus();
    box?.setSelectionRange(box.value.length, box.value.length);
  }, [focus, speaking]);

  const send = async () => {
    if (!ready) return;
    setSending(true);
    await onSend(attach && attachable);
    setSending(false);
    setAttach(false);
  };
  const speak = async () => {
    try {
      if ((await api.voice()).ready) setSpeaking(true);
      else configure("voice");
    } catch (e) {
      report(e);
    }
  };
  const dictated = (spoken: string) => {
    setSpeaking(false);
    if (spoken) onText((now) => (now && !/\s$/.test(now) ? `${now} ${spoken}` : now + spoken));
  };

  const byEnter = settings.send_key === "enter";
  return (
    <form
      className="composer"
      {...zone}
      onSubmit={(e) => {
        e.preventDefault();
        void send();
      }}
    >
      <AttachmentList files={files} onRemove={(id) => onFiles((now) => now.filter((f) => f.id !== id))} />
      <textarea
        ref={input}
        aria-label={t("Message to the agent")}
        placeholder={props.placeholder ?? usual}
        rows={2}
        value={text}
        onChange={(e) => onText(() => e.target.value)}
        onKeyDown={(e) => {
          if (e.key !== "Enter" || e.nativeEvent.isComposing) return;
          const wanted = byEnter ? !e.shiftKey : e.ctrlKey || e.metaKey;
          if (!wanted) return;
          e.preventDefault();
          void send();
        }}
      />
      {speaking ? (
        <Dictation onText={dictated} onCancel={() => setSpeaking(false)} />
      ) : (
        <div className="composer-bar">
          {props.before}
          {choice.provider ? (
            <>
              <ModelPicker choice={choice} onChoice={onChoice} />
              <EffortPicker choice={choice} onChoice={onChoice} />
            </>
          ) : (
            <button type="button" className="button quiet small" onClick={() => configure("providers")}>
              {t("Add a provider")}
            </button>
          )}
          <span className="space" />
          {attachable && (
            <IconButton
              icon={Image}
              label={attach ? t("The figure goes with the message") : t("Show the figure to the agent")}
              aria-pressed={attach}
              onClick={() => setAttach(!attach)}
            />
          )}
          <FilePicker onPick={(picked) => void add(picked)} />
          <IconButton icon={Mic} label={t("Dictate")} onClick={() => void speak()} />
          {running ? (
            <IconButton className="send" icon={Square} size={13} label={t("Stop")} onClick={onStop} />
          ) : (
            <IconButton
              className="send"
              type="submit"
              icon={ArrowUp}
              label={byEnter ? t("Send (Enter)") : t("Send (Ctrl+Enter)")}
              disabled={!ready}
            />
          )}
        </div>
      )}
    </form>
  );
}
