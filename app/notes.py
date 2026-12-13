"""Render downloadable interview notes as one markdown document."""

from __future__ import annotations

from . import questions, scorecard


def _question_prompt(question_id: str) -> str:
    """Return a question's text, or its id if unknown."""
    question = questions.ALL_QUESTIONS.get(question_id)
    return question["prompt"] if question else question_id


def build_notes(session: dict, answers: list[dict],
                coding_results: list[dict]) -> str:
    """Build the full notes document for one session."""
    card = scorecard.build_scorecard(session, answers, coding_results)
    lines = [
        "# Interview Notes — Tech Interviewer Agent",
        "",
        f"- **Candidate:** {session['candidate_name']}"
        + ("  _(demo session)_" if session.get("is_demo") else ""),
        f"- **Email:** {session['email']}",
        f"- **College:** {session['college']}",
        f"- **Role:** {session['role']}",
        f"- **Status:** {card['status']}",
        f"- **Date:** {session['created_at'][:10]}",
        "",
        "## Scorecard summary",
        "",
        "| Skill | Score | Percent |",
        "|---|---|---|",
    ]
    for skill, block in card["skills"].items():
        lines.append(
            f"| {skill} | {block['score']}/{block['max_score']} "
            f"| {block['percent']}% |")
    lines += [
        f"| **Overall** | | **{card['overall_percent']}%** |",
        "",
        f"**Agent recommendation: {card['recommendation']}** "
        f"(Hire ≥ 70%, Hold 50–69%, Reject < 50%)",
        "",
        f"> {card['human_checkpoint']}",
        "",
        "## Concept rounds",
    ]

    if not answers:
        lines += ["", "_No concept answers recorded yet._"]
    for answer in answers:
        lines += [
            "",
            f"### {answer['question_id']} ({answer['category']}) — "
            f"{answer['score']}/{answer['max_score']}",
            "",
            f"**Question:** {_question_prompt(answer['question_id'])}",
            "",
            f"**Answer:** {answer['answer_text']}",
            "",
            f"**Follow-up question:** "
            f"{answer.get('followup_question') or '(not recorded)'}",
            "",
            f"**Follow-up answer:** {answer['followup_text']}",
            "",
            "**Evidence:**",
        ]
        lines += [f"- {item}" for item in answer["evidence"]]
        lines += ["", f"**Feedback:** {answer['feedback']}"]

    lines += ["", "## Coding round"]
    if not coding_results:
        lines += ["", "_No coding submissions recorded yet._"]
    for result in coding_results:
        lines += [
            "",
            f"### {result['question_id']} — {result['score']}/"
            f"{result['max_score']} "
            f"(passed {result['passed']} of {result['total']} hidden tests)",
            "",
            f"**Problem:** {_question_prompt(result['question_id'])}",
            "",
            f"```{result.get('language', 'python')}",
            result["code"].rstrip(),
            "```",
        ]

    lines += [
        "",
        "## Human panel decision",
        "",
        "- **Decision (Hire / Hold / Reject):** ____________________",
        "- **Panel member:** ____________________",
        "- **Date:** ____________________",
        "- **Notes:**",
        "",
        "  ____________________________________________________________",
        "",
        "  ____________________________________________________________",
        "",
    ]
    return "\n".join(lines)
