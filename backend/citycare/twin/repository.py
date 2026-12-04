"""SQLite storage. The SQL is kept portable so Postgres can replace it."""

import json
import sqlite3
from pathlib import Path

from citycare.twin.models import Ambulance, Event, Hospital

SCHEMA = """
CREATE TABLE IF NOT EXISTS hospitals (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL,
    category TEXT NOT NULL, total_beds INTEGER NOT NULL, icu_beds INTEGER NOT NULL,
    occupied_beds INTEGER NOT NULL, occupied_icu INTEGER NOT NULL,
    capacity_label TEXT NOT NULL, capacity_source TEXT NOT NULL,
    capacity_updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ambulances (
    id TEXT PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL, status TEXT NOT NULL,
    base_hospital_id TEXT NOT NULL REFERENCES hospitals(id), destination_id TEXT,
    route TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, sim_time TEXT NOT NULL, kind TEXT NOT NULL,
    severity TEXT NOT NULL, message TEXT NOT NULL, data TEXT NOT NULL
);
"""


class TwinRepository:
    def __init__(self, path: Path | str = ":memory:") -> None:
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def clear(self) -> None:
        with self._db:
            for table in ("events", "ambulances", "hospitals"):
                self._db.execute(f"DELETE FROM {table}")

    def _upsert(self, table: str, row: dict) -> None:
        columns = ", ".join(row)
        slots = ", ".join(f":{c}" for c in row)
        updates = ", ".join(f"{c} = excluded.{c}" for c in row if c != "id")
        sql = f"INSERT INTO {table} ({columns}) VALUES ({slots}) "
        with self._db:
            self._db.execute(sql + f"ON CONFLICT(id) DO UPDATE SET {updates}", row)

    def save_hospital(self, hospital: Hospital) -> None:
        self._upsert("hospitals", hospital.model_dump())

    def hospitals(self) -> list[Hospital]:
        rows = self._db.execute("SELECT * FROM hospitals ORDER BY id")
        return [Hospital.model_validate(dict(r)) for r in rows]

    def save_ambulance(self, ambulance: Ambulance) -> None:
        row = ambulance.model_dump()
        row["route"] = json.dumps(row["route"])
        self._upsert("ambulances", row)

    def ambulances(self) -> list[Ambulance]:
        rows = self._db.execute("SELECT * FROM ambulances ORDER BY id")
        return [Ambulance.model_validate({**r, "route": json.loads(r["route"])}) for r in rows]

    def add_event(self, event: Event) -> Event:
        row = event.model_dump(exclude={"id"})
        row["data"] = json.dumps(row["data"])
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO events (sim_time, kind, severity, message, data) "
                "VALUES (:sim_time, :kind, :severity, :message, :data)",
                row,
            )
        return event.model_copy(update={"id": cursor.lastrowid})

    def events(self, limit: int = 100) -> list[Event]:
        """Newest first."""
        rows = self._db.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))
        return [Event.model_validate({**r, "data": json.loads(r["data"])}) for r in rows]
