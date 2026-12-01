# Pothole Detector

A lightweight web application that lets users upload a road photo, detect potholes using an ONNX object detection model, resolve the road location, and file a simulated municipal repair ticket stored locally. Nothing is sent to a real municipality.

## Features

- Upload road photos via drag-and-drop or file picker (up to 10 MB / 50 MP)
- Detect potholes using a trained single-class ONNX YOLO model (`best.onnx`) with NMS and bounding-box annotation
- Extract GPS coordinates from photo EXIF metadata, or supply them via browser geolocation or manual entry
- Reverse-geocode coordinates through OpenStreetMap Nominatim (with rounded-coordinate TTL caching and transient retry)
- Match places to municipalities using `municipalities.json` and deduplicate nearby reports (within 30 m and 24 hours)
- Save simulated tickets in SQLite (`tickets.db`), annotated evidence photos in `evidence/`, and draft letters in `outbox/`
- Protect endpoints with per-IP sliding-window rate limiting and short-lived detection token caching

## Tech Stack

- **Backend:** Python, FastAPI (`0.163.0`), Uvicorn (`0.54.0`), `python-multipart` (`0.0.33`)
- **Vision & Inference:** ONNX Runtime (`1.32.0`, `CPUExecutionProvider`), OpenCV (`opencv-python-headless==5.0.0.93`), NumPy (`2.5.4`), Pillow (`13.0.0`)
- **Database & External API:** SQLite (`sqlite3`), OpenStreetMap Nominatim reverse-geocoding API
- **Frontend:** Static HTML, CSS, and ES-module JavaScript (`docs/`), deployed to GitHub Pages via [deploy-pages.yml](.github/workflows/deploy-pages.yml)
- **Testing:** Python `unittest` (`httpx==0.28.1` for FastAPI `TestClient`)

## Installation & Setup

1. Clone the repository:
   ```bash
   git clone <your-repo-url>
   cd potholedetector
   ```

2. Create a virtual environment and install dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
   *(Use `pip install -r requirements-dev.txt` if you also want to run the API test suite.)*

3. Start the backend server (and optional Cloudflare quick tunnel):
   ```bash
   python run.py
   ```
   Or run Uvicorn directly:
   ```bash
   uvicorn server:app --host 127.0.0.1 --port 8000
   ```

4. Serve the static frontend over HTTP (required for ES modules):
   ```bash
   python3 -m http.server 5500 --directory docs
   ```
   Then open `http://localhost:5500` in your browser (or open your GitHub Pages URL).

5. Run the test suite:
   ```bash
   .venv/bin/python -m unittest discover -s tests -v
   ```

## Requirements

- **Python:** 3.10+ (tested on CPython 3.12)
- **Runtime dependencies:** Pinned in `requirements.txt`
- **Dev/test dependencies:** Pinned in `requirements-dev.txt`
- **Optional:** `cloudflared` (used by `run.py` when installed to expose a temporary `*.trycloudflare.com` tunnel)

## Architecture

The project separates the FastAPI backend, static frontend, and test suite:

- `server.py` — ASGI entrypoint exposing `app = create_app()`
- `run.py` — Local launcher for Uvicorn and optional `cloudflared` tunnel
- `backend/` — Modular application package:
  - `config.py`, `exceptions.py`, `app.py` — Environment-aware `Settings`, logging setup, domain errors, lifespan management, and FastAPI app factory
  - `api/` — Pydantic request schema (`schemas.py`) and `/health`, `/predict`, `/ticket` endpoints (`routes.py`)
  - `vision/` — Image decoding/pixel-limit checks/EXIF/annotation (`image.py`) and ONNX model inference (`detector.py`)
  - `services/` — Bounded `RateLimiter` (`rate_limiter.py`), `TTLCache` (`cache.py`), and cached Nominatim/municipality lookup (`geocoding.py`)
  - `storage/` — Thread-safe SQLite `TicketRepository` (`database.py`) and evidence/outbox file writers (`files.py`)
- `docs/` — Static frontend (`index.html`, `style.css`, `favicon.svg`, `app.js`, and `js/` modules)
- `tests/` — Unit, API integration, and frontend integrity tests

### Model Upgrades & Configuration

To swap in a newly trained single-class YOLO ONNX `detect` model, either replace `best.onnx` directly or set `POTHOLE_MODEL_PATH`:

```bash
POTHOLE_MODEL_PATH=models/best_v2.onnx python run.py
```

`PotholeDetector` automatically detects fixed square input dimensions from the ONNX input tensor and logs loaded model metadata at startup. Optional environment variables include `POTHOLE_CORS_ORIGINS`, `POTHOLE_DB_PATH`, `POTHOLE_EVIDENCE_DIR`, `POTHOLE_OUTBOX_DIR`, `POTHOLE_MUNICIPALITIES_PATH`, `POTHOLE_MAX_CONCURRENT_INFERENCES`, and `POTHOLE_LOG_LEVEL`.

## License

No formal license file is included in this repository. The project is provided as-is for learning, demonstration, and non-production testing.
