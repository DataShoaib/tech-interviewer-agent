"""In-memory fake of app.db.Database for the test suite.

The real app is PostgreSQL-only and requires DATABASE_URL. Tests
should never need a real database (or real credentials), so they
inject this fake through create_app(db=...). It implements exactly
the same interface and return shapes as the PostgreSQL layer —
session dicts with plan as a list, is_demo as bool, ISO timestamps,
answers with evidence as a list, incrementing row ids, newest-first
session listing — just backed by Python dicts instead of SQL.

The real layer (app/db.py) is thin standard SQL; its pure helpers
(URL normalisation, fail-fast config) are unit-tested in
test_db_config.py.
"""

import uuid
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FakeDatabase:
    backend = "fake"

    def __init__(self):
        self._sessions = {}          # id -> session dict
        self._session_order = []     # insertion order, for newest-first
        self._answers = []           # list of answer dicts
        self._coding_results = []    # list of coding result dicts
        self._next_answer_id = 1
        self._next_coding_id = 1

    # --- sessions -----------------------------------------------------
    def create_session(self, name, email, college, role, plan,
                       first_phase, is_demo=False):
        session_id = uuid.uuid4().hex[:12]
        self._sessions[session_id] = {
            "id": session_id,
            "candidate_name": name,
            "email": email,
            "college": college,
            "role": role,
            "plan": list(plan),
            "position": 0,
            "phase": first_phase,
            "pending_answer": None,
            "pending_followup": None,
            "is_demo": bool(is_demo),
            "tab_switches": 0,
            "created_at": _now(),
        }
        self._session_order.append(session_id)
        return session_id

    def count_sessions(self):
        return len(self._sessions)

    def get_session(self, session_id):
        session = self._sessions.get(session_id)
        if session is None:
            return None
        copy = dict(session)
        copy["plan"] = list(session["plan"])
        return copy

    def update_session(self, session_id, position, phase,
                       pending_answer=None, pending_followup=None):
        session = self._sessions[session_id]
        session["position"] = position
        session["phase"] = phase
        session["pending_answer"] = pending_answer
        session["pending_followup"] = pending_followup

    def find_session_by_email(self, email):
        for sid in self._session_order:
            if self._sessions[sid]["email"].lower() == email.strip().lower():
                return self.get_session(sid)
        return None

    def record_tab_switch(self, session_id):
        self._sessions[session_id]["tab_switches"] += 1
        return self._sessions[session_id]["tab_switches"]

    def list_sessions(self):
        # Newest first, like ORDER BY created_at DESC.
        return [self.get_session(sid)
                for sid in reversed(self._session_order)]

    # --- answers & coding results -------------------------------------
    def save_answer(self, session_id, question_id, category, answer_text,
                    followup_text, score, max_score, evidence, feedback,
                    followup_question=""):
        answer_id = self._next_answer_id
        self._next_answer_id += 1
        self._answers.append({
            "id": answer_id,
            "session_id": session_id,
            "question_id": question_id,
            "category": category,
            "answer_text": answer_text,
            "followup_question": followup_question,
            "followup_text": followup_text,
            "score": score,
            "max_score": max_score,
            "evidence": list(evidence),
            "feedback": feedback,
            "created_at": _now(),
        })
        return answer_id

    def get_answers(self, session_id):
        return [dict(a, evidence=list(a["evidence"]))
                for a in self._answers if a["session_id"] == session_id]

    def save_coding_result(self, session_id, question_id, code, passed,
                           total, score, max_score, language="python"):
        result_id = self._next_coding_id
        self._next_coding_id += 1
        self._coding_results.append({
            "id": result_id,
            "session_id": session_id,
            "question_id": question_id,
            "code": code,
            "passed": passed,
            "total": total,
            "score": score,
            "max_score": max_score,
            "language": language,
            "created_at": _now(),
        })
        return result_id

    def get_coding_results(self, session_id):
        return [dict(r) for r in self._coding_results
                if r["session_id"] == session_id]
