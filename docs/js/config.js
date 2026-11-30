// Application configuration and safe API URL resolution.
export const DEFAULT_API = "http://localhost:8000";
export const SAFE_API =
  /^(https:\/\/[a-z0-9-]+\.trycloudflare\.com|http:\/\/(localhost|127\.0\.0\.1):\d+)$/i;
export const MAX_BYTES = 10 * 1024 * 1024;
export const HEALTH_CHECK_INTERVAL_MS = 20000;

export function resolveApi() {
  let fromUrl = null;
  let saved = null;
  try {
    fromUrl = new URLSearchParams(location.search).get("api");
  } catch {}
  try {
    saved = localStorage.getItem("pothole_api");
  } catch {}

  const candidate = (fromUrl || saved || DEFAULT_API).replace(/\/+$/, "");
  if (!SAFE_API.test(candidate)) return DEFAULT_API;

  if (fromUrl) {
    try {
      localStorage.setItem("pothole_api", candidate);
    } catch {}
    history.replaceState(null, "", location.pathname);
  }
  return candidate;
}
