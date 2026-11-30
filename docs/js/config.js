// Application configuration and dynamic safe API URL resolution.
export const FALLBACK_API = "http://localhost:8000";
export const BUILTIN_SAFE_PATTERNS = [
  /^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/i,
  /^http:\/\/(localhost|127\.0\.0\.1):\d+$/i,
];
export const MAX_BYTES = 10 * 1024 * 1024;
export const HEALTH_CHECK_INTERVAL_MS = 20000;

function readMeta(name) {
  const el = document.querySelector(`meta[name="${name}"]`);
  return el ? el.content.trim() : "";
}

function originPatternToRegex(pattern) {
  const cleaned = pattern.replace(/\/+$/, "");
  const escaped = cleaned
    .replace(/[.+?^${}()|[\]\\]/g, "\\$&")
    .replace(/\\\*/g, "[a-z0-9-]+");
  return new RegExp(`^${escaped}$`, "i");
}

function getAllowedPatterns(defaultApi) {
  const patterns = [...BUILTIN_SAFE_PATTERNS];
  if (location.protocol === "http:" || location.protocol === "https:") {
    patterns.push(originPatternToRegex(location.origin));
  }
  if (defaultApi) {
    try {
      patterns.push(originPatternToRegex(new URL(defaultApi).origin));
    } catch {}
  }
  const extra = readMeta("pothole-api-origins");
  if (extra) {
    extra
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
      .forEach((entry) => patterns.push(originPatternToRegex(entry)));
  }
  return patterns;
}

export function isSafeApi(candidate, allowedPatterns) {
  return allowedPatterns.some((re) => re.test(candidate));
}

export function resolveApi() {
  const configuredDefault = readMeta("pothole-api").replace(/\/+$/, "");
  const defaultApi = configuredDefault || FALLBACK_API;
  const allowedPatterns = getAllowedPatterns(configuredDefault);

  let fromUrl = null;
  let saved = null;
  try {
    fromUrl = new URLSearchParams(location.search).get("api");
  } catch {}
  try {
    saved = localStorage.getItem("pothole_api");
  } catch {}

  const candidate = (fromUrl || saved || defaultApi).replace(/\/+$/, "");
  if (!isSafeApi(candidate, allowedPatterns)) return defaultApi;

  if (fromUrl) {
    try {
      localStorage.setItem("pothole_api", candidate);
    } catch {}
    history.replaceState(null, "", location.pathname);
  }
  return candidate;
}
