"""Shared fake LLM for tests: no real API calls, deterministic replies."""

import json

from app import grading


def install_fake_llm(monkeypatch):
    """Pretend an LLM key is set and answer grading/follow-up prompts."""
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    def fake_call(prompt):
        if "Rubric points:" in prompt:
            return json.dumps({
                "score": 8,
                "evidence": ["Covered: main rubric point"],
                "feedback": "Solid answer with the key points covered.",
            })
        return "Can you explain why that approach works?"

    monkeypatch.setattr(grading, "_call_llm", fake_call)
