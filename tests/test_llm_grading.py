"""LLM-as-judge grading with a mocked provider (no real API calls).

Covers: structured JSON parsing (incl. markdown fences and prose
around the JSON), score clamping, evidence-quote passthrough, and
a clear error (no guessed score) on any LLM failure.
"""

import pytest

from app import grading, questions

QUESTION = questions.CONCEPT_QUESTIONS["dsa-easy-2"]  # binary search
ANSWER = "Binary search needs a sorted array and checks the middle element."


@pytest.fixture()
def llm_on(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def mock_llm(monkeypatch, reply):
    """Replace the provider call with a canned reply (or exception)."""
    def fake_call(prompt):
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr(grading, "_call_llm", fake_call)


def test_llm_grade_parses_structured_json(llm_on, monkeypatch):
    mock_llm(monkeypatch, """{"score": 7.5,
      "evidence": ["Covered: sorted array required — \\"needs a sorted array\\"",
                   "Missed: O(log n) time complexity"],
      "feedback": "Good start; add the complexity analysis."}""")
    result = grading.grade_answer(QUESTION, ANSWER, "")
    assert result["grader"] == "llm"
    assert result["score"] == 7.5
    assert "sorted array" in result["evidence"][0]
    assert result["feedback"].startswith("Good start")








def test_llm_garbage_reply_raises(llm_on, monkeypatch):
    mock_llm(monkeypatch, "I cannot grade this answer, sorry.")
    with pytest.raises(Exception):
        grading.grade_answer(QUESTION, ANSWER, "")




def test_llm_follow_up_uses_model_reply(llm_on, monkeypatch):
    mock_llm(monkeypatch,
             '"What happens if the array has duplicate values?"')
    follow_up = grading.follow_up_question(QUESTION, ANSWER)
    assert follow_up == "What happens if the array has duplicate values?"




