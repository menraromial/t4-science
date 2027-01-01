import { CircleCheck, ExternalLink, LogIn } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, message, type Access, type SignInTarget, type SignInView } from "../api";
import { t, type TextKey } from "../i18n";
import { Spinner } from "../ui";

const POLL_MS = 1000;
const NOTHING: Access = { installed: false, ways: [], signed_in: null, account: "" };

const WAYS: Record<string, [TextKey, TextKey?]> = {
  "claude-plan": ["Sign in to Claude Code", "With a Claude subscription, through the installed command."],
  "claude-console": ["Sign in with the Anthropic Console", "Billed by use, like an API key."],
  chatgpt: ["Sign in with ChatGPT"],
  openrouter: ["Sign in with OpenRouter"],
};

/** Ways to sign in. An agent has to start to tell its own, which takes a few seconds. */
export function useAccess(target: SignInTarget, wanted: boolean) {
  const [access, setAccess] = useState<Access | "asking">(wanted ? "asking" : NOTHING);
  const key = JSON.stringify(target);
  useEffect(() => {
    if (!wanted) return;
    let current = true;
    api.access(JSON.parse(key) as SignInTarget).then(
      (found) => current && setAccess(found),
      () => current && setAccess(NOTHING),
    );
    return () => {
      current = false;
    };
  }, [key, wanted]);
  return access;
}

interface Props {
  access: Access | "asking";
  name: string;
  target: SignInTarget;
  onDone: (provider: string) => void;
  /** Add the provider as it is, when its command is already signed in. */
  onAdd?: () => void;
}

/** Sign-in that goes through the browser of the user and comes back by itself. */
export function SignIn({ access, name, target, onDone, onAdd }: Props) {
  const [view, setView] = useState<SignInView | null>(null);
  const [error, setError] = useState("");
  const waiting = view?.state === "waiting";
  const done = useRef(onDone);
  done.current = onDone;

  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => {
      api.signInView().then((next) => {
        setView(next);
        if (next?.state === "failed") setError(next.error);
        if (next?.state === "done") done.current(next.provider);
      }, (e) => setError(message(e)));
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [waiting]);

  // leaving this page gives up
  const running = useRef(false);
  running.current = waiting;
  useEffect(() => () => void (running.current && api.cancelSignIn().catch(() => {})), []);

  if (access === "asking") {
    return (
      <p className="hint asking" role="status">
        <Spinner /> {t("Looking for the ways to sign in…")}
      </p>
    );
  }
  if (access.ways.length === 0) return null;

  const start = (way: string) => {
    setError("");
    api.signIn(target, way).then(setView, (e) => setError(message(e)));
  };
  const cancel = () => {
    setView(null);
    void api.cancelSignIn().catch(() => {});
  };

  if (waiting) return <Waiting view={view} onCancel={cancel} onError={setError} error={error} />;
  const signedIn = access.signed_in === true;
  return (
    <section className="sign-in">
      {signedIn && (
        <p className="signed-in">
          <CircleCheck size={17} aria-hidden="true" />
          {access.account ? t("Signed in as {account}", { account: access.account }) : t("Signed in")}
        </p>
      )}
      {signedIn && onAdd && (
        <button type="button" className="button primary big" onClick={onAdd}>
          {t("Add this provider")}
        </button>
      )}
      {access.ways.map(({ id, name: given }, i) => {
        const [label, hint] = WAYS[id] ?? [];
        return (
          <div key={id}>
            <button
              type="button"
              className={i === 0 && !signedIn ? "button primary big" : "button big"}
              onClick={() => start(id)}
            >
              <LogIn size={16} aria-hidden="true" />
              {label ? t(label) : given}
            </button>
            {hint && <small>{t(hint)}</small>}
          </div>
        );
      })}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      <p className="hint">
        {access.ways[0]?.id === "openrouter"
          ? t("Your browser opens the page of OpenRouter, which gives a key to T4 Science. You can revoke it on its site.")
          : t("Your browser opens the page of the provider. {name} keeps the sign-in itself: T4 Science does not see your password.", { name })}
      </p>
    </section>
  );
}

interface WaitingProps {
  view: SignInView;
  error: string;
  onCancel: () => void;
  onError: (error: string) => void;
}

function Waiting({ view, error, onCancel, onError }: WaitingProps) {
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const page = view.url || view.other_url;
  return (
    <section className="sign-in" aria-live="polite">
      <p className="signed-in">
        <Spinner size={17} />
        {page ? t("Finish in your browser. This page follows by itself.") : t("Opening your browser…")}
      </p>
      {view.device_code && (
        <p>
          {t("Code to type on the page:")} <kbd className="device-code">{view.device_code}</kbd>
        </p>
      )}
      <div className="form-actions">
        {page && (
          <a className="button" href={page} target="_blank" rel="noreferrer">
            <ExternalLink size={15} aria-hidden="true" />
            {t("Open the page again")}
          </a>
        )}
        <button type="button" className="button quiet" onClick={onCancel}>
          {t("Cancel")}
        </button>
      </div>
      {view.asks_code && view.other_url && (
        <details>
          <summary>{t("The browser does not come back here")}</summary>
          <p className="hint">
            <a className="link" href={view.other_url} target="_blank" rel="noreferrer">
              {t("Open the page that gives a code, then paste it here")}
            </a>
          </p>
          <form
            className="code-form"
            onSubmit={(e) => {
              e.preventDefault();
              setSent(true);
              api.sendCode(code.trim()).catch((failure) => {
                setSent(false);
                onError(message(failure));
              });
            }}
          >
            <input
              required
              aria-label={t("Code of the page")}
              placeholder={t("Code of the page")}
              autoComplete="off"
              spellCheck={false}
              value={code}
              onChange={(e) => {
                setCode(e.target.value);
                setSent(false);
              }}
            />
            <button className="button" disabled={sent}>
              {t("Continue")}
            </button>
          </form>
        </details>
      )}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
