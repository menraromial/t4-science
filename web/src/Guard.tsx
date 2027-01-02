import { RotateCcw } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";
import { message } from "./api";
import { t } from "./i18n";

interface Props {
  /** What is shown. The error goes away when something else is. */
  of: string;
  children: ReactNode;
}
interface State {
  of: string;
  error: unknown;
}

/** A part of the screen whose errors stay in it, so that the rest can still be used. */
export class Guard extends Component<Props, State> {
  override state: State = { of: this.props.of, error: null };

  static getDerivedStateFromError = (error: unknown) => ({ error });
  static getDerivedStateFromProps = ({ of }: Props, state: State) => (of === state.of ? null : { of, error: null });

  override componentDidCatch(error: unknown, { componentStack }: ErrorInfo) {
    console.error(error, componentStack);
  }

  override render() {
    const { error } = this.state;
    if (error === null) return this.props.children;
    return (
      <div className="failure broken" role="alert">
        <strong>{t("This part of the screen cannot be shown.")}</strong>
        <pre>{message(error)}</pre>
        <button type="button" className="button small" onClick={() => this.setState({ error: null })}>
          <RotateCcw size={14} aria-hidden="true" />
          {t("Try again")}
        </button>
      </div>
    );
  }
}
