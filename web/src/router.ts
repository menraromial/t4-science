import { useSyncExternalStore } from "react";

/** Screen in the address: nothing for the home page, a project, one of its conversations. */
export interface Route {
  project: string;
  conversation: string;
}

const read = () => window.location.hash;

export function useRoute(): Route {
  const hash = useSyncExternalStore((listener) => {
    window.addEventListener("hashchange", listener);
    return () => window.removeEventListener("hashchange", listener);
  }, read);
  const [, project = "", conversation = ""] = /^#\/p\/(\w+)(?:\/c\/(\w+))?/.exec(hash) ?? [];
  return { project, conversation };
}

const address = (project: string, conversation: string) =>
  project ? `#/p/${project}${conversation ? `/c/${conversation}` : ""}` : "#/";

export function go(project = "", conversation = "", replace = false) {
  const target = address(project, conversation);
  if (replace) window.location.replace(target);
  else window.location.hash = target;
}

/** Figure that the next screen of a project opens on. */
let wanted = { project: "", figure: "" };

export function goToFigure(project: string, conversation: string, figure: string) {
  wanted = { project, figure };
  go(project, conversation);
}

/** Read once, by the screen of the project. */
export function wantedFigure(project: string) {
  if (wanted.project !== project) return "";
  const { figure } = wanted;
  wanted = { project: "", figure: "" };
  return figure;
}
