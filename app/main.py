"""FastAPI app: candidate interview flow plus panel endpoints."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import (FileResponse, JSONResponse,
                               PlainTextResponse, RedirectResponse)
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import grading, notes, questions, runner, scorecard, seed
from .db import Database

STATIC_DIR = os.path.join(os.path.dirname(__file__), "..", "static")

# Simple console logging: one line per important event, so any problem
# is visible in the terminal / host logs. Never log keys, passwords,
# answers or code — only ids, counts and error types.
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("tech_interviewer")

# Local .env file in the project root, for development runs.
ENV_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def load_env_file(dotenv_path: str | None = None) -> bool:
    """Load a local .env file if present; real env vars still win."""
    return load_dotenv(dotenv_path or ENV_FILE)


_basic_auth = HTTPBasic(auto_error=False)


def _admin_cookie_value(admin_password: str) -> str:
    """Signed cookie proving the admin logged in (no password inside)."""
    return hmac.new(admin_password.encode(), b"panel-admin",
                    hashlib.sha256).hexdigest()


def _is_admin(request: Request,
              credentials: HTTPBasicCredentials | None) -> bool:
    """True when panel access is allowed (cookie or basic login)."""
    admin_password = os.environ.get("ADMIN_PASSWORD")
    if not admin_password:
        return True  # Local development only; set it on the host.
    cookie = request.cookies.get("panel_admin", "")
    if cookie and secrets.compare_digest(
            cookie, _admin_cookie_value(admin_password)):
        return True
    return (
        credentials is not None
        and secrets.compare_digest(credentials.username, "admin")
        and secrets.compare_digest(credentials.password, admin_password)
    )


def require_admin(
        request: Request,
        credentials: HTTPBasicCredentials | None = Depends(_basic_auth)):
    """Allow only the admin (panel) when ADMIN_PASSWORD is set."""
    if not _is_admin(request, credentials):
        logger.warning("Admin login denied for panel access")
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Admin login required")


class LoginIn(BaseModel):
    """Panel login form values."""
    username: str
    password: str


class ProfileIn(BaseModel):
    """Candidate profile sent when starting an interview."""
    candidate_name: str = Field(min_length=1)
    email: str = Field(min_length=3)
    college: str = Field(min_length=1)
    role: str = "Fresher SDE"


class AnswerIn(BaseModel):
    """One concept or follow-up answer from the candidate."""
    answer: str = Field(min_length=1)


class CodeIn(BaseModel):
    """Candidate code sent to run or submit."""
    code: str = Field(min_length=1)
    language: str = "python"


def create_app(db=None) -> FastAPI:
    """Build the app; tests inject a fake database instead of Postgres."""
    app = FastAPI(
        title="Tech Interviewer Agent",
        version="1.0.0",
        description=(
            "Conducts fresher SDE technical rounds (DSA, DBMS, core CS, "
            "coding) and gives the panel a scorecard with evidence."
        ),
    )
    if db is None:
        # Skipped for tests so they never read a real .env.
        load_env_file()
        db = Database()
    app.state.db = db
    seed.seed_demo_session(db)
    logger.info(
        "App started: database=%s llm_grading=%s panel_protected=%s",
        db.backend, grading._llm_configured(),
        bool(os.environ.get("ADMIN_PASSWORD")),
    )

    @app.exception_handler(Exception)
    def unhandled_error(request: Request, exc: Exception):
        """Log the full error, return a clean message to the user."""
        logger.exception("Unhandled error on %s %s",
                         request.method, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Something went wrong on the server. "
                               "Please try again."},
        )

    def get_session_or_404(session_id: str) -> dict:
        """Return the session, or raise a 404 error."""
        session = db.get_session(session_id)
        if session is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
        return session

    def current_question_id(session: dict) -> str | None:
        """Return the current question id, or None when done."""
        if session["position"] >= len(session["plan"]):
            return None
        return session["plan"][session["position"]]

    def progress(session: dict) -> dict:
        """Return position, total and phase for the progress UI."""
        return {
            "position": min(session["position"] + 1, len(session["plan"])),
            "total": len(session["plan"]),
            "phase": session["phase"],
        }

    def advance(session: dict) -> dict:
        """Move to the next question (or finish) and describe what's next."""
        position = session["position"] + 1
        if position >= len(session["plan"]):
            db.update_session(session["id"], position, "done")
            return {"done": True, "message":
                    "Interview complete. The panel will review your scorecard."}
        next_id = session["plan"][position]
        phase = "awaiting_code" if next_id in questions.CODING_PROBLEMS \
            else "awaiting_answer"
        db.update_session(session["id"], position, phase)
        updated = db.get_session(session["id"])
        return {"done": False, "question": questions.public_question(next_id),
                "progress": progress(updated)}

    @app.get("/")
    def candidate_page():
        """Serve the candidate interview page."""
        return FileResponse(os.path.join(STATIC_DIR, "candidate.html"))

    def panel_page_or_login(request: Request, page: str):
        """Serve a panel page, or send the admin to the login page."""
        if not _is_admin(request, None):
            return RedirectResponse("/panel-login", status_code=303)
        return FileResponse(os.path.join(STATIC_DIR, page))

    @app.get("/panel")
    def panel_page(request: Request):
        """Serve the panel page (admin login first)."""
        return panel_page_or_login(request, "panel.html")

    @app.get("/scorecard")
    def scorecard_page(request: Request):
        """Serve the scorecard report page (admin login first)."""
        return panel_page_or_login(request, "scorecard.html")

    @app.get("/panel-login")
    def panel_login_page():
        """Serve the admin login page."""
        return FileResponse(os.path.join(STATIC_DIR, "login.html"))

    @app.post("/api/panel/login")
    def panel_login(body: LoginIn):
        """Check username/password and set the admin cookie."""
        admin_password = os.environ.get("ADMIN_PASSWORD")
        ok = bool(admin_password) and \
            secrets.compare_digest(body.username, "admin") and \
            secrets.compare_digest(body.password, admin_password)
        if not ok:
            logger.warning("Admin login denied for panel access")
            raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                                "Wrong username or password")
        response = JSONResponse({"ok": True})
        response.set_cookie("panel_admin",
                            _admin_cookie_value(admin_password),
                            httponly=True, samesite="lax",
                            max_age=60 * 60 * 12)
        logger.info("Admin logged in to the panel")
        return response

    @app.get("/panel-logout")
    def panel_logout():
        """Clear the admin cookie and return to the login page."""
        response = RedirectResponse("/panel-login", status_code=303)
        response.delete_cookie("panel_admin")
        return response

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/api/health")
    def health():
        """Report app status, LLM grading and database backend."""
        return {"status": "ok", "llm_grading": grading._llm_configured(),
                "database": db.backend,
                "panel_protected": bool(os.environ.get("ADMIN_PASSWORD"))}

    @app.post("/api/sessions")
    def start_session(profile: ProfileIn):
        """Start an interview and return the first question."""
        # One attempt per email: the same email cannot interview twice.
        if db.find_session_by_email(profile.email) is not None:
            logger.info("Second attempt blocked for an email that "
                        "already interviewed")
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "This email has already taken the interview. "
                "Please contact the hiring team if you need help.",
            )
        plan = questions.build_round_plan()
        first_phase = "awaiting_code" if plan[0] in questions.CODING_PROBLEMS \
            else "awaiting_answer"
        session_id = db.create_session(
            profile.candidate_name, profile.email, profile.college,
            profile.role, plan, first_phase,
        )
        session = db.get_session(session_id)
        logger.info("Interview started: session=%s", session_id)
        return {
            "session_id": session_id,
            "question": questions.public_question(plan[0]),
            "progress": progress(session),
        }

    @app.get("/api/sessions/{session_id}/current")
    def current(session_id: str):
        """Return the current question for a session."""
        session = get_session_or_404(session_id)
        question_id = current_question_id(session)
        if question_id is None or session["phase"] == "done":
            return {"done": True}
        return {"done": False,
                "question": questions.public_question(question_id),
                "progress": progress(session),
                "phase": session["phase"],
                "follow_up": session.get("pending_followup") or "",
                "pending_answer": session.get("pending_answer") or ""}

    @app.post("/api/sessions/{session_id}/answer")
    def submit_answer(session_id: str, body: AnswerIn):
        """Save the main answer and return a follow-up question."""
        session = get_session_or_404(session_id)
        if session["phase"] != "awaiting_answer":
            raise HTTPException(status.HTTP_409_CONFLICT, f"Not expecting an answer now (phase={session['phase']})")
        question = questions.ALL_QUESTIONS[current_question_id(session)]
        follow_up = grading.follow_up_question(question, body.answer)
        db.update_session(session_id, session["position"],
                          "awaiting_followup", pending_answer=body.answer,
                          pending_followup=follow_up)
        return {"follow_up": follow_up}

    @app.post("/api/sessions/{session_id}/followup")
    def submit_followup(session_id: str, body: AnswerIn):
        """Grade the answer with its follow-up, then advance."""
        session = get_session_or_404(session_id)
        if session["phase"] != "awaiting_followup":
            raise HTTPException(status.HTTP_409_CONFLICT, f"Not expecting a follow-up now (phase={session['phase']})")
        question = questions.ALL_QUESTIONS[current_question_id(session)]
        try:
            result = grading.grade_answer(
                question, session["pending_answer"] or "", body.answer)
        except Exception:
            logger.exception(
                "Grading failed: session=%s question=%s",
                session_id, question["id"])
            # Grading failed: keep the answer and phase so the
            # candidate can simply submit again.
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Grading is temporarily unavailable. "
                "Your answer is saved — please submit again in a moment.",
            )
        db.save_answer(
            session_id, question["id"], question["category"],
            session["pending_answer"] or "", body.answer,
            result["score"], question["max_score"],
            result["evidence"], result["feedback"],
            followup_question=session.get("pending_followup") or "",
        )
        logger.info("Answer graded: session=%s question=%s score=%s/%s",
                    session_id, question["id"], result["score"],
                    question["max_score"])
        # The score is for the panel; the candidate never sees it.
        return advance(session)

    def checked_language(language: str) -> str:
        """Reject coding languages the runner does not support."""
        if language not in runner.LANGUAGES:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"Unsupported language: {language}. "
                f"Choose one of {sorted(runner.LANGUAGES)}.")
        return language

    @app.post("/api/sessions/{session_id}/coding/run")
    def run_code(session_id: str, body: CodeIn):
        """Run candidate code against the hidden tests."""
        session = get_session_or_404(session_id)
        if session["phase"] != "awaiting_code":
            raise HTTPException(status.HTTP_409_CONFLICT, f"Not in the coding round (phase={session['phase']})")
        problem = questions.CODING_PROBLEMS[current_question_id(session)]
        result = runner.run_tests(body.code, problem["tests"],
                                  language=checked_language(body.language))
        # Pass/fail counts only; expected outputs stay hidden.
        return {"passed": result["passed"], "total": result["total"],
                "results": result["results"]}

    @app.post("/api/sessions/{session_id}/coding/submit")
    def submit_code(session_id: str, body: CodeIn):
        """Score the submitted code, save it, then advance."""
        session = get_session_or_404(session_id)
        if session["phase"] != "awaiting_code":
            raise HTTPException(status.HTTP_409_CONFLICT, f"Not in the coding round (phase={session['phase']})")
        problem = questions.CODING_PROBLEMS[current_question_id(session)]
        result = runner.run_tests(body.code, problem["tests"],
                                  language=checked_language(body.language))
        score = round(problem["max_score"] * result["passed"] / result["total"], 1)
        db.save_coding_result(session_id, problem["id"], body.code,
                              result["passed"], result["total"],
                              score, problem["max_score"],
                              language=body.language)
        logger.info("Coding submitted: session=%s problem=%s "
                    "language=%s passed=%s/%s",
                    session_id, problem["id"], body.language,
                    result["passed"], result["total"])
        response = advance(session)
        response["coding_result"] = {"passed": result["passed"],
                                     "total": result["total"]}
        return response

    @app.post("/api/sessions/{session_id}/tab-switch")
    def record_tab_switch(session_id: str):
        """Count a candidate leaving the interview tab (panel flag)."""
        get_session_or_404(session_id)
        count = db.record_tab_switch(session_id)
        logger.info("Tab switch flagged: session=%s count=%s",
                    session_id, count)
        return {"tab_switches": count}

    @app.get("/api/panel/sessions", dependencies=[Depends(require_admin)])
    def panel_sessions():
        """List all sessions with their score summary."""
        rows = []
        for session in db.list_sessions():
            card = scorecard.build_scorecard(
                session, db.get_answers(session["id"]),
                db.get_coding_results(session["id"]))
            rows.append({
                "session_id": session["id"],
                "candidate_name": session["candidate_name"],
                "email": session["email"],
                "college": session["college"],
                "role": session["role"],
                "is_demo": bool(session.get("is_demo")),
                "tab_switches": session.get("tab_switches", 0),
                "status": card["status"],
                "overall_percent": card["overall_percent"],
                "recommendation": card["recommendation"],
                "created_at": session["created_at"],
            })
        return {"sessions": rows}

    @app.get("/api/panel/sessions/{session_id}", dependencies=[Depends(require_admin)])
    def panel_session_detail(session_id: str):
        """Return one session with its answers and coding results."""
        session = get_session_or_404(session_id)
        return {
            "session": {k: session[k] for k in
                        ("id", "candidate_name", "email", "college", "role",
                         "phase", "created_at")},
            "answers": db.get_answers(session_id),
            "coding_results": db.get_coding_results(session_id),
        }

    @app.get("/api/panel/sessions/{session_id}/scorecard", dependencies=[Depends(require_admin)])
    def panel_scorecard(session_id: str):
        """Return the scorecard for one session."""
        session = get_session_or_404(session_id)
        return scorecard.build_scorecard(
            session, db.get_answers(session_id),
            db.get_coding_results(session_id))

    @app.get("/api/panel/sessions/{session_id}/notes", dependencies=[Depends(require_admin)])
    def panel_notes(session_id: str):
        """Download the interview notes as a markdown file."""
        session = get_session_or_404(session_id)
        text = notes.build_notes(
            session, db.get_answers(session_id),
            db.get_coding_results(session_id))
        safe_name = "".join(
            char if char.isalnum() else "-"
            for char in session["candidate_name"].lower()).strip("-")
        return PlainTextResponse(
            text,
            media_type="text/markdown",
            headers={"Content-Disposition":
                     f'attachment; filename="interview-notes-{safe_name}.md"'},
        )

    return app


if __name__ == "__main__":
    # Run directly: uvicorn app.main:create_app --factory also works.
    import uvicorn

    uvicorn.run(create_app(), host="0.0.0.0",
                port=int(os.environ.get("PORT", "8000")))
