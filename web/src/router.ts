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
