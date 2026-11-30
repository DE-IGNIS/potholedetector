"""SQLite repository for storing and deduplicating pothole tickets."""
from datetime import datetime, timedelta, timezone
import sqlite3
import threading

from backend.services.geocoding import haversine_meters


class TicketRepository:
    """Thread-safe SQLite repository for ticket records."""

    def __init__(self, db_path: str):
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._closed = False
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS tickets (
                    id TEXT PRIMARY KEY,
                    created_at TEXT,
                    lat REAL,
                    lon REAL,
                    place TEXT,
                    address TEXT,
                    municipality TEXT,
                    email TEXT,
                    pothole_count INTEGER,
                    max_conf REAL,
                    status TEXT
                )"""
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tickets_created_at ON tickets(created_at)"
            )
            self._conn.commit()

    def close(self) -> None:
        """Close the SQLite connection idempotently."""
        with self._lock:
            if not self._closed:
                self._conn.close()
                self._closed = True

    @staticmethod
    def row_to_ticket(row: tuple, duplicate: bool = False) -> dict:
        tid, created, lat, lon, place, address, muni, _email, count, _max_conf, status = row
        return {
            "ticket_id": tid,
            "created_at": created,
            "lat": lat,
            "lon": lon,
            "place": place,
            "address": address,
            "municipality": muni,
            "pothole_count": count,
            "status": status,
            "duplicate": duplicate,
        }

    def find_recent_nearby(
        self,
        lat: float,
        lon: float,
        dedupe_hours: int,
        dedupe_meters: float,
    ) -> tuple | None:
        """Return an existing ticket row within the given time and distance window."""
        since = (datetime.now(timezone.utc) - timedelta(hours=dedupe_hours)).isoformat(
            timespec="seconds"
        )
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tickets WHERE created_at >= ?", (since,)
            ).fetchall()
        for row in rows:
            if haversine_meters(lat, lon, row[2], row[3]) <= dedupe_meters:
                return row
        return None

    def insert(self, row: tuple) -> None:
        """Insert a new ticket row into the database."""
        with self._lock:
            self._conn.execute("INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?,?,?,?)", row)
            self._conn.commit()
