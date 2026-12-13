"""PostgreSQL storage for sessions, answers and coding results."""

from __future__ import annotations

import json
import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

MISSING_URL_MESSAGE = (
    "DATABASE_URL is not set. This app stores its data in PostgreSQL "
    "and needs a connection string to start.\n"
    "Create one: AWS Console -> RDS -> Create database -> "
    "PostgreSQL -> Easy create -> Free tier, then build "
    "postgresql://postgres:PASSWORD@ENDPOINT:5432/postgres\n"
    "Then give it to the app one of these ways:\n"
    '  export DATABASE_URL="postgres://..."   (local shell)\n'
    "  or put DATABASE_URL=postgres://... in a local .env file "
    "(copy .env.example to .env; loaded automatically at startup)\n"
    "  or set it as an environment variable on your host "
    "(AWS / Docker -e flag).\n"
    "Never commit it to git or paste it in chat — it contains the "
    "database password. (.env is gitignored.)"
)

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        candidate_name TEXT NOT NULL,
        email TEXT NOT NULL,
        college TEXT NOT NULL,
        role TEXT NOT NULL,
        plan TEXT NOT NULL,          -- JSON list of question ids
        position INTEGER NOT NULL,   -- index into plan
        phase TEXT NOT NULL,         -- awaiting_answer | awaiting_followup | awaiting_code | done
        pending_answer TEXT,         -- main answer waiting for its follow-up answer
        pending_followup TEXT,       -- follow-up question asked for it
        is_demo BOOLEAN NOT NULL DEFAULT FALSE,
        tab_switches INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )""",
    """
    CREATE TABLE IF NOT EXISTS answers (
        id SERIAL PRIMARY KEY,
        session_id TEXT NOT NULL,
        question_id TEXT NOT NULL,
        category TEXT NOT NULL,
        answer_text TEXT NOT NULL,
        followup_question TEXT NOT NULL DEFAULT '',
        followup_text TEXT NOT NULL,
        score DOUBLE PRECISION NOT NULL,
        max_score DOUBLE PRECISION NOT NULL,
        evidence TEXT NOT NULL,      -- JSON list
        feedback TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
    """
    CREATE TABLE IF NOT EXISTS coding_results (
        id SERIAL PRIMARY KEY,
        session_id TEXT NOT NULL,
        question_id TEXT NOT NULL,
        code TEXT NOT NULL,
        passed INTEGER NOT NULL,
        total INTEGER NOT NULL,
        score DOUBLE PRECISION NOT NULL,
        max_score DOUBLE PRECISION NOT NULL,
        language TEXT NOT NULL DEFAULT 'python',
        created_at TEXT NOT NULL
    )""",
]

_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "")


def normalize_database_url(url: str) -> str:
    """Make a hosted Postgres URL ready for psycopg."""
    # Cloud hosts may give postgres:// and need SSL; localhost stays.
    url = url.strip().strip('"').strip("'")
    # Pasting the whole .env line as the value still works.
    while url.upper().startswith("DATABASE_URL="):
        url = url.split("=", 1)[1].strip().strip('"').strip("'")
    # SQLAlchemy-style URLs (postgresql+psycopg://) work too.
    if url.startswith("postgresql+"):
        url = "postgresql://" + url.split("://", 1)[1]
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    parts = urlparse(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    host = (parts.hostname or "").lower()
    if "sslmode" not in query and host not in _LOCAL_HOSTS:
        query["sslmode"] = "require"
    return urlunparse(parts._replace(query=urlencode(query)))


def _now() -> str:
    """Return the current UTC time as ISO text."""
    return datetime.now(timezone.utc).isoformat()


class Database:
    """One method per database operation the app needs."""

    backend = "postgres"

    def __init__(self, database_url: str | None = None):
        """Connect using DATABASE_URL, or fail fast with instructions."""
        url = database_url or os.environ.get("DATABASE_URL", "")
        if not url or not url.strip():
            raise RuntimeError(MISSING_URL_MESSAGE)
        self.database_url = normalize_database_url(url)
        self._init_schema()

    @contextmanager
    def _connect(self):
        """One short-lived connection per operation; commit on success."""
        # Imported here so tests can import this module without the driver.
        import psycopg
        from psycopg.rows import dict_row

        connection = psycopg.connect(
            self.database_url, row_factory=dict_row, connect_timeout=5)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _init_schema(self) -> None:
        """Create the tables if they do not exist yet."""
        with self._connect() as connection:
            for statement in SCHEMA:
                connection.execute(statement)
            self._migrate(connection)

    def _migrate(self, connection) -> None:
        """Add columns introduced after a database was first created."""
        rows = connection.execute(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'sessions'"
        ).fetchall()
        columns = {row["column_name"] for row in rows}
        if "is_demo" not in columns:
            connection.execute(
                "ALTER TABLE sessions"
                " ADD COLUMN is_demo BOOLEAN NOT NULL DEFAULT FALSE")
        rows = connection.execute(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'coding_results'"
        ).fetchall()
        coding_columns = {row["column_name"] for row in rows}
        if "language" not in coding_columns:
            connection.execute(
                "ALTER TABLE coding_results"
                " ADD COLUMN language TEXT NOT NULL DEFAULT 'python'")
        if "pending_followup" not in columns:
            connection.execute(
                "ALTER TABLE sessions ADD COLUMN pending_followup TEXT")
        rows = connection.execute(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'answers'"
        ).fetchall()
        answer_columns = {row["column_name"] for row in rows}
        if "followup_question" not in answer_columns:
            connection.execute(
                "ALTER TABLE answers ADD COLUMN followup_question"
                " TEXT NOT NULL DEFAULT ''")
        if "tab_switches" not in columns:
            connection.execute(
                "ALTER TABLE sessions"
                " ADD COLUMN tab_switches INTEGER NOT NULL DEFAULT 0")

    @staticmethod
    def _session_dict(row: dict) -> dict:
        """Turn a session row into a dict with its plan parsed."""
        session = dict(row)
        session["plan"] = json.loads(session["plan"])
        return session

    def create_session(self, name: str, email: str, college: str, role: str,
                       plan: list[str], first_phase: str,
                       is_demo: bool = False) -> str:
        """Insert a new session and return its id."""
        session_id = uuid.uuid4().hex[:12]
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO sessions (id, candidate_name, email, college,"
                " role, plan, position, phase, pending_answer, is_demo,"
                " created_at) VALUES (%s, %s, %s, %s, %s, %s, 0, %s,"
                " NULL, %s, %s)",
                (session_id, name, email, college, role, json.dumps(plan),
                 first_phase, is_demo, _now()),
            )
        return session_id

    def count_sessions(self) -> int:
        """Return how many sessions exist."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM sessions").fetchone()
        return row["n"]

    def get_session(self, session_id: str) -> dict | None:
        """Return one session by id, or None."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM sessions WHERE id = %s",
                (session_id,)).fetchone()
        if row is None:
            return None
        return self._session_dict(row)

    def update_session(self, session_id: str, position: int, phase: str,
                       pending_answer: str | None = None,
                       pending_followup: str | None = None) -> None:
        """Save the current position, phase and pending answer."""
        with self._connect() as connection:
            connection.execute(
                "UPDATE sessions SET position = %s, phase = %s,"
                " pending_answer = %s, pending_followup = %s WHERE id = %s",
                (position, phase, pending_answer, pending_followup,
                 session_id),
            )

    def find_session_by_email(self, email: str) -> dict | None:
        """Return the session for an email, if one already exists."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM sessions WHERE lower(email) = lower(%s)"
                " ORDER BY created_at LIMIT 1", (email.strip(),),
            ).fetchone()
        return self._session_dict(row) if row else None

    def record_tab_switch(self, session_id: str) -> int:
        """Count one tab switch for a session and return the total."""
        with self._connect() as connection:
            row = connection.execute(
                "UPDATE sessions SET tab_switches = tab_switches + 1"
                " WHERE id = %s RETURNING tab_switches", (session_id,),
            ).fetchone()
        return row["tab_switches"] if row else 0

    def list_sessions(self) -> list[dict]:
        """Return all sessions, newest first."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM sessions ORDER BY created_at DESC").fetchall()
        return [self._session_dict(row) for row in rows]

    def save_answer(self, session_id: str, question_id: str, category: str,
                    answer_text: str, followup_text: str, score: float,
                    max_score: float, evidence: list[str],
                    feedback: str, followup_question: str = "") -> int:
        """Store one graded concept answer and return its id."""
        with self._connect() as connection:
            row = connection.execute(
                "INSERT INTO answers (session_id, question_id, category,"
                " answer_text, followup_question, followup_text, score,"
                " max_score, evidence, feedback, created_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                " RETURNING id",
                (session_id, question_id, category, answer_text,
                 followup_question, followup_text, score, max_score,
                 json.dumps(evidence), feedback, _now()),
            ).fetchone()
        return row["id"]

    def get_answers(self, session_id: str) -> list[dict]:
        """Return all answers for a session, in order."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM answers WHERE session_id = %s ORDER BY id",
                (session_id,)).fetchall()
        answers = []
        for row in rows:
            answer = dict(row)
            answer["evidence"] = json.loads(answer["evidence"])
            answers.append(answer)
        return answers

    def save_coding_result(self, session_id: str, question_id: str, code: str,
                           passed: int, total: int, score: float,
                           max_score: float,
                           language: str = "python") -> int:
        """Store one coding result and return its id."""
        with self._connect() as connection:
            row = connection.execute(
                "INSERT INTO coding_results (session_id, question_id, code,"
                " passed, total, score, max_score, language, created_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (session_id, question_id, code, passed, total, score,
                 max_score, language, _now()),
            ).fetchone()
        return row["id"]

    def get_coding_results(self, session_id: str) -> list[dict]:
        """Return all coding results for a session, in order."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM coding_results WHERE session_id = %s"
                " ORDER BY id",
                (session_id,)).fetchall()
        return [dict(row) for row in rows]
