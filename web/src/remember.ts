/** Small display choices. A cookie is kept when the port of the application changes, which a
 * local storage is not, and the desktop window reads the theme in it. */

const YEAR = 365 * 24 * 3600;

export function remembered(name: string) {
  const found = document.cookie.split("; ").find((c) => c.startsWith(`t4-${name}=`));
  return found ? decodeURIComponent(found.slice(found.indexOf("=") + 1)) : "";
}

export function remember(name: string, value: string | number) {
  const text = encodeURIComponent(value);
  document.cookie = `t4-${name}=${text}; path=/; max-age=${YEAR}; samesite=strict`;
}
