import type { Choice, Settings } from "./api";

/** Who answers, with which model and which effort. */
type Providers = Settings["providers"];

/** The provider of a former message may have been removed or turned off since. */
export const usable = (choice: Choice | null, providers: Providers) =>
  choice && providers.some((p) => p.id === choice.provider && p.enabled) ? choice : null;

/** Choice of the last message. */
export function usual({ provider, providers }: { provider: string; providers: Providers }): Choice {
  const found = providers.find((p) => p.id === provider);
  return { provider, model: found?.model ?? "", effort: found?.effort ?? "" };
}

export const withChoice = (settings: Settings, { provider, model, effort }: Choice): Settings => ({
  ...settings,
  provider,
  providers: settings.providers.map((p) => (p.id === provider ? { ...p, model, effort } : p)),
});
