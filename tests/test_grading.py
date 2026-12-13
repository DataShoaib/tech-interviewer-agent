"""Grading is LLM-only: no key means a clear error, never a guessed score."""

import pytest

from app import grading, questions

QUESTION = questions.CONCEPT_QUESTIONS["dsa-easy-2"]  # binary search
ANSWER = "Binary search needs a sorted array and checks the middle element."


def test_grade_answer_without_keys_raises(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        grading.grade_answer(QUESTION, ANSWER, "")


def test_follow_up_without_keys_comes_from_bank(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert grading.follow_up_question(QUESTION, "any answer") == QUESTION["follow_up"]
