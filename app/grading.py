"""Grade concept answers against the rubric and ask follow-ups."""

from __future__ import annotations

import json
import logging
import os
import re

logger = logging.getLogger("tech_interviewer.grading")

# LiteLLM routes, Groq first, Gemini as fallback.
# llama-3.3-70b-versatile was retired by Groq in Aug 2026;
# gpt-oss-120b is Groq's named replacement.
GROQ_MODEL = "groq/openai/gpt-oss-120b"
# gemini-2.0-flash was shut down in Jun 2026; 3.6-flash replaces it.
GEMINI_MODEL = "gemini/gemini-3.6-flash"
LLM_TIMEOUT_SECONDS = 20


def _llm_configured() -> bool:
    """Return True when an LLM API key is set."""
    return bool(os.environ.get("GROQ_API_KEY")
                or os.environ.get("GEMINI_API_KEY"))


def _llm_models() -> list[str]:
    """Return the LLM models to try, Groq first, Gemini as fallback."""
    models = []
    if os.environ.get("GROQ_API_KEY"):
        models.append(os.environ.get("LLM_MODEL") or GROQ_MODEL)
    if os.environ.get("GEMINI_API_KEY"):
        models.append(GEMINI_MODEL)
    return models


def _call_llm(prompt: str) -> str:
    """Call the LLM once, trying each configured model in order."""
    import litellm  # lazy: app must run without litellm installed

    last_error = None
    for model in _llm_models():
        try:
            response = litellm.completion(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                timeout=LLM_TIMEOUT_SECONDS,
                max_tokens=1500,
            )
            return response.choices[0].message.content
        except Exception as exc:  # provider down / bad key -> try next model
            logger.warning("LLM provider failed: model=%s error=%s",
                           model, type(exc).__name__)
            last_error = exc
    raise RuntimeError(f"All LLM providers failed: {last_error}")




def _grading_prompt(question: dict, answer: str, followup_answer: str) -> str:
    """Build the LLM-as-judge prompt for one answer."""
    rubric_lines = "\n".join(
        f"{i}. {point['point']}" for i, point in enumerate(question["rubric"], 1))
    return f"""You are grading a fresher SDE interview answer against a fixed rubric.
Score ONLY against the rubric points below. Ignore the candidate's college,
background and writing style. Judge the main answer and the follow-up
answer together.

Question: {question['prompt']}

Rubric points:
{rubric_lines}

Maximum score: {question['max_score']}

Candidate answer:
\"\"\"{answer}\"\"\"

Candidate follow-up answer:
\"\"\"{followup_answer}\"\"\"

Reply with ONLY a JSON object in exactly this shape, no markdown fences,
no text before or after:
{{"score": <number between 0 and {question['max_score']}>,
  "evidence": ["Covered: <rubric point> — \\"<short exact quote from the candidate>\\"",
               "Missed: <rubric point>"],
  "feedback": "<one or two sentences of constructive feedback>"}}

Rules:
- One evidence entry per rubric point, in rubric order.
- Start each entry with "Covered:", "Partial:" or "Missed:".
- For Covered/Partial entries, quote the candidate's own words (max 12 words).
- The score must reflect how many rubric points are covered."""


def _extract_json(raw: str) -> dict:
    """Pull the first JSON object out of an LLM reply."""
    if not raw or not raw.strip():
        raise ValueError("Empty LLM reply")
    text = re.sub(r"```(?:json)?", "", raw).strip()
    start = text.find("{")
    if start == -1:
        raise ValueError("LLM reply contains no JSON object")
    # Walk braces to find the matching close, ignoring braces in strings.
    depth, in_string, escaped = 0, False, False
    for i in range(start, len(text)):
        char = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start:i + 1])
    raise ValueError("LLM reply JSON is truncated")


def _parse_grade(raw: str, question: dict) -> dict:
    """Validate an LLM grading reply and return the standard shape."""
    parsed = _extract_json(raw)
    if not isinstance(parsed, dict) or "score" not in parsed:
        raise ValueError("LLM grade is missing a score")
    score = float(parsed["score"])  # tolerates "7.5" as a string
    score = max(0.0, min(score, float(question["max_score"])))

    evidence = parsed.get("evidence") or []
    if isinstance(evidence, str):
        evidence = [evidence]
    evidence = [str(item).strip() for item in evidence if str(item).strip()][:8]
    if not evidence:
        raise ValueError("LLM grade has no evidence")

    feedback = str(parsed.get("feedback") or "").strip()
    if not feedback:
        feedback = "Graded against the rubric; see evidence above."
    return {"score": round(score, 1), "evidence": evidence,
            "feedback": feedback, "grader": "llm"}


def grade_with_llm(question: dict, answer: str, followup_answer: str) -> dict:
    """Grade an answer with the LLM judge."""
    raw = _call_llm(_grading_prompt(question, answer, followup_answer))
    return _parse_grade(raw, question)


def grade_answer(question: dict, answer: str, followup_answer: str) -> dict:
    """Grade an answer with the LLM judge against the rubric.

    Raises when no LLM key is configured or every provider fails;
    the caller asks the candidate to retry instead of guessing a score.
    """
    if not _llm_configured():
        raise RuntimeError(
            "LLM grading is not configured: set GROQ_API_KEY or "
            "GEMINI_API_KEY in the environment.")
    return grade_with_llm(question, answer, followup_answer)



def follow_up_question(question: dict, answer: str) -> str:
    """Return one follow-up question that probes the answer."""
    if _llm_configured():
        try:
            prompt = (
                "You are a technical interviewer for a fresher SDE role. "
                f"Question asked: {question['prompt']}\n"
                f"Candidate answered: {answer}\n"
                "Ask ONE short follow-up question that probes their reasoning "
                "or an edge case. Do not reveal the correct answer. "
                "Reply with only the question."
            )
            text = _call_llm(prompt).strip().strip('"').strip()
            # Use the first usable line of the reply as the question.
            for line in text.splitlines():
                line = line.strip()
                if len(line) >= 10:
                    return line[:300]
        except Exception:
            pass
    return question["follow_up"]
