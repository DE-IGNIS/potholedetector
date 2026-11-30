// HTTP client helpers for communicating with the model server.

export async function apiRequest(baseUrl, path, options, onOffline) {
  let res;
  try {
    res = await fetch(baseUrl + path, options);
  } catch {
    if (onOffline) onOffline();
    throw new Error(
      "Can't reach the model server. Start it with “python run.py” and open the link it prints."
    );
  }

  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : "Please check the details and try again."
    );
  }
  return body;
}

export async function checkServerHealth(baseUrl) {
  const res = await fetch(baseUrl + "/health", { cache: "no-store" });
  if (!res.ok) throw new Error("Server health check failed");
}
