"""Integration tests for the FastAPI routes and server entrypoint."""
import os
import tempfile
import unittest

import cv2
from fastapi.testclient import TestClient
import numpy as np

from backend.app import create_app
from backend.config import Settings
import server


class _StubDetector:
    def __init__(self, detections):
        self._detections = detections

    def detect(self, _img, _conf):
        return list(self._detections)


def _make_jpeg_bytes() -> bytes:
    arr = np.zeros((120, 160, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", arr)
    assert ok
    return buf.tobytes()


class ApiIntegrationTests(unittest.TestCase):
    def _build_client(self, tmp_dir: str, detections: list[dict]) -> TestClient:
        settings = Settings(
            db_path=os.path.join(tmp_dir, "tickets.db"),
            evidence_dir=os.path.join(tmp_dir, "evidence"),
            outbox_dir=os.path.join(tmp_dir, "outbox"),
            max_upload_bytes=50_000,
        )
        app = create_app(
            settings=settings,
            detector=_StubDetector(detections),
            geocoder=lambda lat, lon, **_kw: {
                "place": "Indore",
                "address": "AB Road, Indore, Madhya Pradesh",
            },
        )
        return TestClient(app)

    def test_server_entrypoint_health(self):
        client = TestClient(server.app)
        res = client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok"})

    def test_predict_and_ticket_flow_with_dedupe(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self._build_client(
                tmp,
                [{"box": [10.0, 10.0, 50.0, 50.0], "conf": 0.91}],
            )

            # Predict
            res = client.post(
                "/predict",
                files={"file": ("road.jpg", _make_jpeg_bytes(), "image/jpeg")},
            )
            self.assertEqual(res.status_code, 200)
            pred = res.json()
            self.assertEqual(pred["count"], 1)
            self.assertTrue(pred["image"].startswith("data:image/jpeg;base64,"))
            det_id = pred["detection_id"]

            # Create ticket
            t_res = client.post(
                "/ticket",
                json={"detection_id": det_id, "lat": 22.7196, "lon": 75.8577},
            )
            self.assertEqual(t_res.status_code, 200)
            ticket = t_res.json()
            self.assertFalse(ticket["duplicate"])
            self.assertEqual(ticket["municipality"], "Indore Municipal Corporation")
            self.assertEqual(ticket["pothole_count"], 1)
            tid = ticket["ticket_id"]

            self.assertTrue(os.path.exists(os.path.join(tmp, "evidence", f"{tid}.jpg")))
            self.assertTrue(os.path.exists(os.path.join(tmp, "outbox", f"{tid}.txt")))

            # Duplicate within 30m returns existing ticket
            dup_res = client.post(
                "/ticket",
                json={"detection_id": det_id, "lat": 22.71965, "lon": 75.85772},
            )
            self.assertEqual(dup_res.status_code, 200)
            dup = dup_res.json()
            self.assertTrue(dup["duplicate"])
            self.assertEqual(dup["ticket_id"], tid)

    def test_settings_from_env_overrides_model_path_and_cors(self):
        prev_model = os.environ.get("POTHOLE_MODEL_PATH")
        prev_cors = os.environ.get("POTHOLE_CORS_ORIGINS")
        try:
            os.environ["POTHOLE_MODEL_PATH"] = "/custom/models/pothole_v2.onnx"
            os.environ["POTHOLE_CORS_ORIGINS"] = "https://site.example, http://localhost:3000"
            cfg = Settings.from_env()
            self.assertEqual(cfg.model_path, "/custom/models/pothole_v2.onnx")
            self.assertEqual(cfg.cors_origins, ("https://site.example", "http://localhost:3000"))
        finally:
            if prev_model is None:
                os.environ.pop("POTHOLE_MODEL_PATH", None)
            else:
                os.environ["POTHOLE_MODEL_PATH"] = prev_model
            if prev_cors is None:
                os.environ.pop("POTHOLE_CORS_ORIGINS", None)
            else:
                os.environ["POTHOLE_CORS_ORIGINS"] = prev_cors

    def test_lifespan_closes_db_and_creates_created_at_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(
                db_path=os.path.join(tmp, "tickets.db"),
                evidence_dir=os.path.join(tmp, "evidence"),
                outbox_dir=os.path.join(tmp, "outbox"),
            )
            app = create_app(
                settings=settings,
                detector=_StubDetector([]),
                geocoder=lambda *_a, **_kw: None,
            )
            with TestClient(app) as client:
                self.assertEqual(client.get("/health").status_code, 200)
                idx = app.state.repo._conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='index' AND name='idx_tickets_created_at'"
                ).fetchone()
                self.assertIsNotNone(idx)
            self.assertTrue(app.state.repo._closed)

    def test_rate_limit_returns_429_for_predict_and_ticket(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(
                db_path=os.path.join(tmp, "tickets.db"),
                evidence_dir=os.path.join(tmp, "evidence"),
                outbox_dir=os.path.join(tmp, "outbox"),
                predict_rate_limit=1,
                ticket_rate_limit=1,
            )
            app = create_app(
                settings=settings,
                detector=_StubDetector([{"box": [0.0, 0.0, 10.0, 10.0], "conf": 0.9}]),
                geocoder=lambda *_a, **_kw: {"place": "Indore", "address": "AB Road"},
            )
            with TestClient(app) as client:
                ok_pred = client.post(
                    "/predict",
                    files={"file": ("road.jpg", _make_jpeg_bytes(), "image/jpeg")},
                )
                self.assertEqual(ok_pred.status_code, 200)
                limited_pred = client.post(
                    "/predict",
                    files={"file": ("road.jpg", _make_jpeg_bytes(), "image/jpeg")},
                )
                self.assertEqual(limited_pred.status_code, 429)

                det_id = ok_pred.json()["detection_id"]
                ok_ticket = client.post(
                    "/ticket",
                    json={"detection_id": det_id, "lat": 22.7196, "lon": 75.8577},
                )
                self.assertEqual(ok_ticket.status_code, 200)
                limited_ticket = client.post(
                    "/ticket",
                    json={"detection_id": det_id, "lat": 22.7196, "lon": 75.8577},
                )
                self.assertEqual(limited_ticket.status_code, 429)

    def test_predict_and_ticket_logs_key_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self._build_client(
                tmp,
                [{"box": [10.0, 10.0, 50.0, 50.0], "conf": 0.91}],
            )
            with self.assertLogs("backend", level="INFO") as logs:
                pred = client.post(
                    "/predict",
                    files={"file": ("road.jpg", _make_jpeg_bytes(), "image/jpeg")},
                ).json()
                client.post(
                    "/ticket",
                    json={"detection_id": pred["detection_id"], "lat": 22.7196, "lon": 75.8577},
                )
            joined = "\n".join(logs.output)
            self.assertIn("1 pothole(s) detected", joined)
            self.assertIn("Filed ticket PH-", joined)

    def test_error_responses(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self._build_client(tmp, [])

            # Invalid image -> 400
            bad = client.post(
                "/predict",
                files={"file": ("bad.jpg", b"not-an-image", "image/jpeg")},
            )
            self.assertEqual(bad.status_code, 400)

            # Oversized payload -> 413
            big = client.post(
                "/predict",
                files={"file": ("big.jpg", b"x" * 60_000, "image/jpeg")},
            )
            self.assertEqual(big.status_code, 413)

            # Unknown detection_id -> 404
            missing = client.post(
                "/ticket",
                json={"detection_id": "nonexistent", "lat": 22.7, "lon": 75.8},
            )
            self.assertEqual(missing.status_code, 404)

            # 0 potholes detected -> 400 when filing ticket
            pred = client.post(
                "/predict",
                files={"file": ("clean.jpg", _make_jpeg_bytes(), "image/jpeg")},
            ).json()
            no_potholes = client.post(
                "/ticket",
                json={"detection_id": pred["detection_id"], "lat": 22.7, "lon": 75.8},
            )
            self.assertEqual(no_potholes.status_code, 400)


if __name__ == "__main__":
    unittest.main()
