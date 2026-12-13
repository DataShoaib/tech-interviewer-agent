"""Build the skill-wise scorecard and hire/hold/reject recommendation."""

from __future__ import annotations

SKILLS = ["DSA", "DBMS", "Core CS", "Coding"]
HIRE_THRESHOLD_PERCENT = 70
HOLD_THRESHOLD_PERCENT = 50


def _skill_block(entries: list[dict]) -> dict:
    """Total the score, percent and evidence for one skill."""
    earned = sum(entry["score"] for entry in entries)
    possible = sum(entry["max_score"] for entry in entries)
    percent = round(100 * earned / possible) if possible else 0
    evidence = []
    for entry in entries:
        evidence.extend(entry.get("evidence", []))
    return {
        "score": round(earned, 1),
        "max_score": possible,
        "percent": percent,
        "evidence": evidence[:10],
    }


def _recommendation(overall_percent: int) -> str:
    """Map the overall percent to a recommendation for the panel."""
    if overall_percent >= HIRE_THRESHOLD_PERCENT:
        return "Hire"
    if overall_percent >= HOLD_THRESHOLD_PERCENT:
        return "Hold"
    return "Reject"


def build_scorecard(session: dict, answers: list[dict],
                    coding_results: list[dict]) -> dict:
    """Combine answers and coding results into one scorecard."""
    by_skill: dict[str, list[dict]] = {skill: [] for skill in SKILLS}
    for answer in answers:
        by_skill[answer["category"]].append(answer)
    for result in coding_results:
        by_skill["Coding"].append({
            "score": result["score"],
            "max_score": result["max_score"],
            "evidence": [
                f"{result['question_id']}: passed {result['passed']}"
                f" of {result['total']} hidden tests"
            ],
        })

    skills = {skill: _skill_block(entries)
              for skill, entries in by_skill.items()}
    earned = sum(skill["score"] for skill in skills.values())
    possible = sum(skill["max_score"] for skill in skills.values())
    overall = round(100 * earned / possible) if possible else 0

    return {
        "session_id": session["id"],
        "candidate_name": session["candidate_name"],
        "email": session["email"],
        "college": session["college"],
        "role": session["role"],
        "is_demo": bool(session.get("is_demo")),
        "status": "completed" if session["phase"] == "done" else "in progress",
        "skills": skills,
        "overall_percent": overall,
        "recommendation": _recommendation(overall),
        # Recommendation only; the human panel takes the final decision.
        "human_checkpoint": (
            "Recommendation only — the final hiring decision is taken "
            "by the human panel."
        ),
    }
