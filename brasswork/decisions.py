"""Staff decisions, kept in their own SQLite database that the pipeline never touches.

Decisions are only ever added. The latest one recorded for an application id is its current one.
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

# The decisions a staff member can record, and how the app names them.
DECISION_TYPES = {
    "book": "Book an induction",
    "more-information": "Ask for more information",
    "decline": "Decline",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id TEXT NOT NULL,
    submitted_at TEXT NOT NULL,
    decision TEXT NOT NULL,
    note TEXT NOT NULL,
    staff TEXT NOT NULL,
    override_acknowledged INTEGER NOT NULL,
    overridden_checks TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS no_changes BEFORE UPDATE ON decisions
    BEGIN SELECT RAISE(ABORT, 'decisions are only ever added'); END;
CREATE TRIGGER IF NOT EXISTS no_removals BEFORE DELETE ON decisions
    BEGIN SELECT RAISE(ABORT, 'decisions are only ever added'); END;
"""


@dataclass
class Decision:
    """One row of the history."""

    number: int  # the order it was recorded in
    application_id: str
    submitted_at: str  # of the version of the application decided on
    decision: str  # a key of DECISION_TYPES
    note: str  # the reason for a decline, the note for an override, or anything the staff member adds
    staff: str
    override_acknowledged: bool
    overridden_checks: str  # the failed or unclear checks a booking went ahead despite, as shown then
    decided_at: str  # UTC

    @property
    def label(self) -> str:
        return DECISION_TYPES.get(self.decision, self.decision)


class DecisionStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def add(self, application_id: str, submitted_at: str, decision: str, note: str, staff: str,
            override_acknowledged: bool, overridden_checks: str) -> None:
        decided_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        connection = sqlite3.connect(self.path)  # makes the file if there is none yet
        try:
            connection.executescript(SCHEMA)
            connection.execute(
                "INSERT INTO decisions (application_id, submitted_at, decision, note, staff, override_acknowledged,"
                " overridden_checks, decided_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (application_id, submitted_at, decision, note, staff, int(override_acknowledged), overridden_checks,
                 decided_at),
            )
            connection.commit()
        finally:
            connection.close()

    def all(self) -> list[Decision]:
        """Every decision, oldest first."""
        if not self.path.exists():  # no decision yet; reading pages writes nothing
            return []
        connection = sqlite3.connect(self.path)
        try:
            connection.executescript(SCHEMA)
            rows = connection.execute(
                "SELECT number, application_id, submitted_at, decision, note, staff, override_acknowledged,"
                " overridden_checks, decided_at FROM decisions ORDER BY number"
            ).fetchall()
        finally:
            connection.close()
        return [
            Decision(number, application_id, submitted_at, decision, note, staff, bool(acknowledged), overridden,
                     decided_at)
            for number, application_id, submitted_at, decision, note, staff, acknowledged, overridden, decided_at
            in rows
        ]

    def latest(self) -> dict[str, Decision]:
        """The current decision for each application id that has one."""
        return {decision.application_id: decision for decision in self.all()}
