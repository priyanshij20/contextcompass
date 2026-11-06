"""SQLite checkpoints and append-only experiment events for local pilots."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .models import AppState


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class StorageConflict(RuntimeError):
    pass


class SessionStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, participant_id TEXT, created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, metadata TEXT NOT NULL, state TEXT NOT NULL,
                    internal TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS events (
                    session_id TEXT NOT NULL REFERENCES sessions(id), sequence INTEGER NOT NULL,
                    action TEXT NOT NULL, outcome TEXT NOT NULL, started_at TEXT NOT NULL,
                    duration_ms REAL NOT NULL, arguments TEXT NOT NULL, details TEXT NOT NULL,
                    state TEXT NOT NULL, internal TEXT NOT NULL, metadata TEXT NOT NULL,
                    PRIMARY KEY(session_id, sequence)
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def create(self, metadata: dict, *, participant_id: str | None = None,
               session_id: str | None = None, state: AppState | None = None,
               internal: dict | None = None) -> dict:
        session_id = session_id or uuid4().hex
        now = timestamp()
        state = state or AppState()
        internal = internal or {"turn": 0, "proposal_confidence": {}}
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
                (session_id, participant_id, now, now, json.dumps(metadata),
                 state.model_dump_json(), json.dumps(internal)))
            db.execute("INSERT INTO events VALUES (?, 0, ?, 'success', ?, 0, '{}', '{}', ?, ?, ?)",
                (session_id, "session_imported" if state.messages else "session_created", now,
                 state.model_dump_json(), json.dumps(internal), json.dumps(metadata)))
        return self.load(session_id)

    def load(self, session_id: str) -> dict:
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        if row is None:
            raise KeyError(session_id)
        result = dict(row)
        for name in ["metadata", "state", "internal"]:
            result[name] = json.loads(result[name])
        return result

    def record(self, session_id: str, expected_version: int, *, action: str,
               outcome: str, started_at: str, duration_ms: float, arguments: dict,
               details: dict, state: AppState, internal: dict, metadata: dict) -> int:
        sequence = expected_version + 1
        state_json, internal_json, metadata_json = state.model_dump_json(), json.dumps(internal), json.dumps(metadata)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            updated = db.execute("""UPDATE sessions SET updated_at=?, state=?, internal=?,
                metadata=?, version=? WHERE id=? AND version=?""",
                (timestamp(), state_json, internal_json, metadata_json, sequence, session_id, expected_version))
            if updated.rowcount != 1:
                raise StorageConflict("The session changed in another process. Reload it before continuing.")
            db.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (session_id, sequence, action, outcome, started_at, duration_ms,
                 json.dumps(arguments), json.dumps(details), state_json, internal_json, metadata_json))
        return sequence

    def export(self, session_id: str) -> dict:
        # Read metadata and checkpoints from one consistent SQLite snapshot.
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            session = db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
            if session is None:
                raise KeyError(session_id)
            rows = db.execute("SELECT * FROM events WHERE session_id=? ORDER BY sequence", (session_id,)).fetchall()
        events = []
        for row in rows:
            event = dict(row)
            for name in ["arguments", "details", "state", "internal", "metadata"]:
                event[name] = json.loads(event[name])
            events.append(event)
        return {"format_version": 1, "session": {
            "id": session_id, "participant_id": session["participant_id"],
            "created_at": session["created_at"], "updated_at": session["updated_at"],
            "version": session["version"], "metadata": json.loads(session["metadata"]),
        }, "events": events}

    def replay(self, session_id: str, sequence: int) -> AppState:
        with closing(self.connect()) as db:
            row = db.execute("SELECT state FROM events WHERE session_id=? AND sequence=?",
                             (session_id, sequence)).fetchone()
        if row is None:
            raise KeyError((session_id, sequence))
        return AppState.model_validate_json(row["state"])
