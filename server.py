"""Pothole detector backend entrypoint.

POST /predict  photo -> detections, annotated image, EXIF location (if any)
POST /ticket   detection + location -> ticket for the responsible municipality
GET  /health   used by the website to show "server online"

Tickets are SIMULATED: saved to tickets.db, with a letter in outbox/ and the
evidence photo in evidence/. Nothing is emailed to a real municipality.
"""
from backend.app import create_app

app = create_app()
