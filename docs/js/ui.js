// DOM manipulation and UI rendering helpers.

export const $ = (id) => document.getElementById(id);

export function setServer(state, text) {
  $("server-pill").dataset.state = state;
  $("server-text").textContent = text;
}

export function setStep(n) {
  document.querySelectorAll(".steps li").forEach((li) => {
    const s = Number(li.dataset.step);
    li.dataset.state = s < n ? "done" : s === n ? "active" : "";
  });
}

export function setStatus(msg, isError = false) {
  const el = $("status");
  el.textContent = msg;
  el.classList.toggle("error", isError);
}

export function showFilePreview(fileName, previewUrl) {
  $("preview").src = previewUrl;
  $("fname").textContent = fileName;
  $("drop-empty").hidden = true;
  $("drop-preview").hidden = false;
  $("actions").hidden = false;
}

export function clearFilePreview() {
  $("file").value = "";
  $("preview").removeAttribute("src");
  $("drop-empty").hidden = false;
  $("drop-preview").hidden = true;
  $("actions").hidden = true;
}

export function hideResults() {
  $("result").hidden = true;
  $("ticket").hidden = true;
}

export function renderLocation(coords) {
  const text = $("loc-text");
  text.textContent = "";
  if (coords) {
    const strong = document.createElement("strong");
    strong.textContent = `${coords.lat.toFixed(5)}, ${coords.lon.toFixed(5)}`;
    text.append("Location ", strong, ` (${coords.source}). Not right? Set another below.`);
  } else {
    text.textContent =
      "This photo has no location data. Share your current location or paste coordinates (for example, copied from a map).";
  }
  $("file-ticket").disabled = !coords;
}

export function showResult(detection, coords) {
  const n = detection.count;
  $("result-img").src = detection.image;
  $("count").textContent = n;
  $("count-label").textContent = n === 1 ? "pothole detected" : "potholes detected";
  $("none-msg").hidden = n > 0;
  $("locate").hidden = n === 0;
  $("result").hidden = false;
  if (n > 0) renderLocation(coords);
  setStep(2);
  $("result").scrollIntoView({ behavior: "smooth", block: "start" });
}

export function showTicket(ticket) {
  // textContent only: address and place names come from a third-party lookup
  $("t-kicker").textContent = ticket.duplicate ? "Already reported" : "Ticket filed";
  $("t-id").textContent = ticket.ticket_id;
  $("t-msg").textContent = ticket.duplicate
    ? "This spot was already reported in the last 24 hours, so no new ticket was needed."
    : "Success! Your report has been filed with the municipality for this location.";
  $("t-muni").textContent = ticket.municipality;
  $("t-loc").textContent =
    ticket.address || `${ticket.lat.toFixed(5)}, ${ticket.lon.toFixed(5)}`;
  $("t-count").textContent = String(ticket.pothole_count);
  $("t-time").textContent = new Date(ticket.created_at).toLocaleString();
  $("ticket").hidden = false;
  setStep(3);
  $("ticket").scrollIntoView({ behavior: "smooth", block: "start" });
}
