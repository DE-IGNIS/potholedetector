import { apiRequest, checkServerHealth } from "./js/api.js";
import { HEALTH_CHECK_INTERVAL_MS, MAX_BYTES, resolveApi } from "./js/config.js";
import { getDeviceLocation, parseCoordinates } from "./js/location.js";
import {
  $,
  clearFilePreview,
  hideResults,
  renderLocation,
  setServer,
  setStatus,
  setStep,
  showFilePreview,
  showResult,
  showTicket,
} from "./js/ui.js";

const API = resolveApi();

let file = null;
let previewUrl = null;
let detection = null; // response from /predict
let coords = null; // { lat, lon, source }

const markOffline = () => setServer("offline", "Model server offline");

async function checkServer() {
  setServer("checking", "Checking server…");
  try {
    await checkServerHealth(API);
    setServer("online", "Model server online");
  } catch {
    markOffline();
  }
}

function resetResults() {
  detection = null;
  coords = null;
  hideResults();
}

function chooseFile(selected) {
  if (!selected) return;
  if (!selected.type.startsWith("image/")) {
    setStatus("Please choose an image file.", true);
    return;
  }
  if (selected.size > MAX_BYTES) {
    setStatus("That photo is larger than 10 MB.", true);
    return;
  }

  resetResults();
  file = selected;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = URL.createObjectURL(selected);
  showFilePreview(selected.name, previewUrl);
  setStatus("");
  setStep(1);
}

function clearFile() {
  file = null;
  if (previewUrl) {
    URL.revokeObjectURL(previewUrl);
    previewUrl = null;
  }
  clearFilePreview();
  setStatus("");
  resetResults();
  setStep(1);
}

// ---------- 1. choose a photo ----------
$("file").addEventListener("change", (e) => chooseFile(e.target.files[0]));
$("clear").addEventListener("click", clearFile);
$("again").addEventListener("click", () => {
  clearFile();
  window.scrollTo({ top: 0, behavior: "smooth" });
});

const drop = $("drop");
["dragenter", "dragover"].forEach((ev) =>
  drop.addEventListener(ev, (e) => {
    e.preventDefault();
    drop.classList.add("over");
  })
);
["dragleave", "drop"].forEach((ev) =>
  drop.addEventListener(ev, (e) => {
    e.preventDefault();
    drop.classList.remove("over");
  })
);
drop.addEventListener("drop", (e) => chooseFile(e.dataTransfer.files[0]));

// ---------- 2. detect ----------
$("detect").addEventListener("click", async () => {
  if (!file) return;
  $("detect").disabled = true;
  resetResults();
  setStatus("Detecting potholes…");
  try {
    const form = new FormData();
    form.append("file", file);
    detection = await apiRequest(API, "/predict", { method: "POST", body: form }, markOffline);
    setServer("online", "Model server online");
    coords = detection.exif_location
      ? { ...detection.exif_location, source: "from the photo" }
      : null;
    showResult(detection, coords);
    setStatus("");
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    $("detect").disabled = false;
  }
});

// ---------- location ----------
$("use-loc").addEventListener("click", async () => {
  setStatus("Getting your location…");
  try {
    const pos = await getDeviceLocation();
    coords = { ...pos, source: "from your device" };
    renderLocation(coords);
    setStatus("");
  } catch (err) {
    setStatus(err.message, true);
  }
});

$("manual").addEventListener("submit", (e) => {
  e.preventDefault();
  const parsed = parseCoordinates($("manual-input").value);
  if (!parsed) {
    setStatus("Enter coordinates like 22.7196, 75.8577.", true);
    return;
  }
  coords = { ...parsed, source: "entered manually" };
  renderLocation(coords);
  setStatus("");
});

// ---------- 3. file the ticket ----------
$("file-ticket").addEventListener("click", async () => {
  if (!detection || !coords) return;
  const btn = $("file-ticket");
  btn.disabled = true;
  setStatus("Filing your ticket…");
  try {
    const ticket = await apiRequest(
      API,
      "/ticket",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          detection_id: detection.detection_id,
          lat: coords.lat,
          lon: coords.lon,
        }),
      },
      markOffline
    );
    showTicket(ticket);
    setStatus("");
  } catch (err) {
    setStatus(err.message, true);
    btn.disabled = false;
  }
});

// ---------- start ----------
checkServer();
setInterval(checkServer, HEALTH_CHECK_INTERVAL_MS);
