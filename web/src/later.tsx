import { useEffect, useState, type ComponentType } from "react";

/** A part of the interface in its own file, read when it is first needed or before with `load`.
 *
 * React.lazy would also do it, but holds back what it reveals for 0.3 s after an empty screen. */
export function later<P extends object>(read: () => Promise<ComponentType<P>>) {
  let found: ComponentType<P> | undefined;
  let reading: Promise<void> | undefined;
  const load = () =>
    (reading ??= read().then(
      (part) => void (found = part),
      (reason) => {
        reading = undefined; // the next attempt may work
        throw reason;
      },
    ));
  function Later(props: P) {
    const [Part, setPart] = useState(() => found);
    const [failure, setFailure] = useState<{ reason: unknown }>();
    useEffect(() => {
      if (!Part) load().then(() => setPart(() => found), (reason) => setFailure({ reason }));
    }, [Part]);
    if (failure) throw failure.reason; // for the nearest Guard
    return Part ? <Part {...props} /> : null;
  }
  return Object.assign(Later, { load });
}
