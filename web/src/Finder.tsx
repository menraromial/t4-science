import { CornerDownLeft, Search } from "lucide-react";
import { Dialog } from "radix-ui";
import { useEffect, useMemo, useRef, useState } from "react";
import { offeredCommands, search, type Command } from "./commands";
import { t, type TextKey } from "./i18n";

const SHOWN = 8; // of each group while several are listed
const ALL = 60;

/** Ctrl+K: opens a project, a conversation, a figure or a setting by its name. */
export function Finder({ commands, onClose }: { commands: Command[]; onClose: () => void }) {
  const [text, setText] = useState("");
  const [at, setAt] = useState(0);
  const list = useRef<HTMLDivElement>(null);
  const all = useMemo(() => [...offeredCommands(), ...commands], [commands]);
  const groups = useMemo(() => {
    const found = new Map<TextKey, Command[]>();
    for (const command of search(all, text)) {
      found.set(command.group, [...(found.get(command.group) ?? []), command]);
    }
    const most = found.size > 1 ? SHOWN : ALL;
    return [...found].map(([group, items]) => [group, items.slice(0, most)] as const);
  }, [all, text]);
  const lines = groups.flatMap(([, items]) => items);
  const chosen = Math.min(at, lines.length - 1);

  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }, [chosen, groups]);

  const run = (command?: Command) => {
    if (!command) return;
    onClose();
    command.run();
  };
  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="finder" aria-describedby={undefined} onCloseAutoFocus={(e) => e.preventDefault()}>
          <Dialog.Title className="visually-hidden">{t("Go to")}</Dialog.Title>
          <div className="finder-box">
            <Search size={17} aria-hidden="true" />
            <input
              autoFocus
              role="combobox"
              aria-expanded="true"
              aria-controls="found"
              aria-activedescendant={lines.length ? `found-${chosen}` : undefined}
              aria-label={t("Go to")}
              placeholder={t("A project, a figure, a conversation, a setting")}
              value={text}
              onChange={(e) => {
                setText(e.target.value);
                setAt(0);
              }}
              onKeyDown={(e) => {
                const way = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0;
                if (way && lines.length) {
                  e.preventDefault();
                  setAt((chosen + way + lines.length) % lines.length);
                } else if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  run(lines[chosen]);
                }
              }}
            />
          </div>
          <div ref={list} id="found" className="finder-list" role="listbox" aria-label={t("Go to")}>
            {groups.map(([group, items]) => (
              <section key={group} role="group" aria-label={t(group)}>
                <h3 aria-hidden="true">{t(group)}</h3>
                {items.map((command) => {
                  const index = lines.indexOf(command);
                  const Icon = command.icon;
                  return (
                    <button
                      key={index}
                      id={`found-${index}`}
                      type="button"
                      role="option"
                      tabIndex={-1}
                      className="row"
                      aria-selected={index === chosen}
                      onPointerMove={() => index !== chosen && setAt(index)}
                      onClick={() => run(command)}
                    >
                      <Icon size={15} aria-hidden="true" />
                      <span className="label">{command.name}</span>
                      {index === chosen ? (
                        <small>
                          <CornerDownLeft size={13} aria-hidden="true" />
                        </small>
                      ) : (
                        command.hint && <small>{command.hint}</small>
                      )}
                    </button>
                  );
                })}
              </section>
            ))}
            {lines.length === 0 && <p className="finder-none">{t("Nothing has this name.")}</p>}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
