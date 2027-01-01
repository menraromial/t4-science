import { Check, LoaderCircle, X, type LucideIcon } from "lucide-react";
import { AlertDialog, Dialog, DropdownMenu, Switch as RadixSwitch, Tooltip } from "radix-ui";
import { useRef, type ComponentProps, type ReactNode } from "react";
import { t } from "./i18n";
import type { Question } from "./shared";

const cx = (...names: (string | false | undefined)[]) => names.filter(Boolean).join(" ");

export function Tip({ text, children }: { text: ReactNode; children: ReactNode }) {
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content className="tip" sideOffset={6} collisionPadding={8}>
          {text}
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}

interface IconButtonProps extends ComponentProps<"button"> {
  icon: LucideIcon;
  label: string;
  size?: number;
}

/** Button with a picture only: its name is in the tooltip and read aloud. */
export function IconButton({ icon: Icon, label, size = 16, className, ...rest }: IconButtonProps) {
  return (
    <Tip text={label}>
      <button type="button" className={cx("icon-button", className)} aria-label={label} {...rest}>
        <Icon size={size} aria-hidden="true" />
      </button>
    </Tip>
  );
}

export const Spinner = ({ size = 15 }: { size?: number }) => (
  <LoaderCircle className="spinner" size={size} aria-hidden="true" />
);

export function Switch(props: { label: string; on: boolean; disabled?: boolean; onChange: (on: boolean) => void }) {
  return (
    <RadixSwitch.Root
      className="switch"
      aria-label={props.label}
      checked={props.on}
      disabled={props.disabled}
      onCheckedChange={props.onChange}
    >
      <RadixSwitch.Thumb />
    </RadixSwitch.Root>
  );
}

interface SegmentedProps<T extends string> {
  label: string;
  value: T;
  options: { value: T; label: string; icon?: LucideIcon }[];
  disabled?: boolean;
  onChange: (value: T) => void;
}

export function Segmented<T extends string>({ label, value, options, disabled, onChange }: SegmentedProps<T>) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map(({ value: option, label: name, icon: Icon }) => (
        <button
          key={option}
          type="button"
          disabled={disabled}
          aria-pressed={value === option}
          onClick={() => onChange(option)}
        >
          {Icon && <Icon size={14} aria-hidden="true" />}
          {name}
        </button>
      ))}
    </div>
  );
}

/* --- menus --------------------------------------------------------------- */

interface MenuProps {
  trigger: ReactNode;
  align?: "start" | "center" | "end";
  side?: "top" | "bottom";
  children: ReactNode;
}

export function Menu({ trigger, align = "end", side = "bottom", children }: MenuProps) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>{trigger}</DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className="menu" align={align} side={side} sideOffset={5} collisionPadding={10}>
          {children}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

interface MenuItemProps {
  icon?: LucideIcon;
  danger?: boolean;
  disabled?: boolean;
  onSelect: () => void;
  children: ReactNode;
}

export function MenuItem({ icon: Icon, danger, disabled, onSelect, children }: MenuItemProps) {
  return (
    <DropdownMenu.Item className={cx("menu-item", danger && "danger")} disabled={disabled} onSelect={onSelect}>
      {Icon && <Icon size={15} aria-hidden="true" />}
      <span className="menu-text">{children}</span>
    </DropdownMenu.Item>
  );
}

export const MenuLine = () => <DropdownMenu.Separator className="menu-line" />;
export const MenuTitle = ({ children }: { children: ReactNode }) => (
  <DropdownMenu.Label className="menu-title">{children}</DropdownMenu.Label>
);

interface MenuChoiceProps {
  value: string;
  options: { value: string; label: string; hint?: string }[];
  onChange: (value: string) => void;
}

export function MenuChoice({ value, options, onChange }: MenuChoiceProps) {
  return (
    <DropdownMenu.RadioGroup value={value} onValueChange={onChange}>
      {options.map((option) => (
        <DropdownMenu.RadioItem key={option.value} value={option.value} className="menu-item">
          <span className="menu-text">
            {option.label}
            {option.hint && <small>{option.hint}</small>}
          </span>
          <DropdownMenu.ItemIndicator>
            <Check size={15} aria-hidden="true" />
          </DropdownMenu.ItemIndicator>
        </DropdownMenu.RadioItem>
      ))}
    </DropdownMenu.RadioGroup>
  );
}

/* --- dialogs ------------------------------------------------------------- */

interface ModalProps {
  title: string;
  className?: string;
  onClose: () => void;
  children: ReactNode;
}

/** The field to fill in first is focused, when the window has one. */
function focusField(event: Event) {
  const field = (event.currentTarget as HTMLElement).querySelector<HTMLElement>("[data-first]");
  if (!field) return;
  event.preventDefault();
  field.focus({ preventScroll: true });
}

export function Modal({ title, className, onClose, children }: ModalProps) {
  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className={cx("dialog", className)} aria-describedby={undefined} onOpenAutoFocus={focusField}>
          <header className="dialog-head">
            <Dialog.Title>{title}</Dialog.Title>
            <Dialog.Close asChild>
              <button type="button" className="icon-button" aria-label={t("Close")}>
                <X size={16} aria-hidden="true" />
              </button>
            </Dialog.Close>
          </header>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function Confirm({ question, onAnswer }: { question: Question; onAnswer: (yes: boolean) => void }) {
  const cancel = useRef<HTMLButtonElement>(null);
  return (
    <AlertDialog.Root open onOpenChange={(open) => !open && onAnswer(false)}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="overlay" />
        <AlertDialog.Content
          className="dialog confirm"
          onOpenAutoFocus={(e) => {
            e.preventDefault();
            cancel.current?.focus();
          }}
        >
          <AlertDialog.Title>{question.title}</AlertDialog.Title>
          <AlertDialog.Description>{question.text}</AlertDialog.Description>
          <div className="dialog-foot">
            <AlertDialog.Cancel asChild>
              <button ref={cancel} className="button">{t("Cancel")}</button>
            </AlertDialog.Cancel>
            <button
              className={cx("button", question.danger ? "danger-fill" : "primary")}
              onClick={() => onAnswer(true)}
            >
              {question.action}
            </button>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}

/* --- layout -------------------------------------------------------------- */

interface ResizerProps {
  label: string;
  value: number;
  min: number;
  max: number;
  /** New value for a position of the pointer. */
  at: (x: number) => number;
  step: number;
  onChange: (value: number) => void;
}

/** Vertical bar between two columns, moved with the mouse or the arrow keys. */
export function Resizer({ label, value, min, max, at, step, onChange }: ResizerProps) {
  const set = (wanted: number) => onChange(Math.min(max, Math.max(min, wanted)));
  return (
    <div
      className="resizer"
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      aria-valuenow={Math.round(value)}
      aria-valuemin={min}
      aria-valuemax={max}
      tabIndex={0}
      onPointerDown={(e) => {
        e.preventDefault();
        e.currentTarget.setPointerCapture(e.pointerId);
        document.body.classList.add("resizing");
      }}
      onPointerMove={(e) => e.currentTarget.hasPointerCapture(e.pointerId) && set(at(e.clientX))}
      onLostPointerCapture={() => document.body.classList.remove("resizing")}
      onKeyDown={(e) => {
        const way = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (!way) return;
        e.preventDefault();
        set(value + way * step);
      }}
    />
  );
}
