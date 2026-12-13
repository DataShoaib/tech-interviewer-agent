"""Load the question bank and build the fixed interview plan."""

from __future__ import annotations

import json
import os

BANK_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "question_bank.json")


def load_bank() -> dict:
    """Read the question bank JSON file."""
    with open(BANK_PATH, encoding="utf-8") as file:
        return json.load(file)


# Starter templates per coding language (bank holds the Python one).
STARTER_CODE = {
    "javascript": (
        "const data = require('fs').readFileSync(0, 'utf8')"
        ".trim().split(/\\s+/);\n// your code here\n"
    ),
    "cpp": (
        "#include <bits/stdc++.h>\nusing namespace std;\n\n"
        "int main() {\n    // your code here\n    return 0;\n}\n"
    ),
}

BANK = load_bank()
CONCEPT_QUESTIONS = {q["id"]: q for q in BANK["questions"]}
CODING_PROBLEMS = {q["id"]: q for q in BANK["coding_problems"]}
ALL_QUESTIONS = {**CONCEPT_QUESTIONS, **CODING_PROBLEMS}


def _first_question_ids(category: str, difficulty: str, count: int) -> list[str]:
    """Return the first matching question ids, in bank order."""
    matching = [q["id"] for q in BANK["questions"]
                if q["category"] == category and q["difficulty"] == difficulty]
    return matching[:count]


def build_round_plan() -> list[str]:
    """Return the same question order for every candidate."""
    plan = []
    plan += _first_question_ids("DSA", "easy", 1)
    plan += _first_question_ids("DSA", "medium", 1)
    plan += _first_question_ids("DSA", "hard", 1)
    plan += _first_question_ids("DBMS", "easy", 1)
    plan += _first_question_ids("DBMS", "medium", 1)
    # One core CS question each: OS, networks, OOP.
    for prefix in ("os-", "net-", "oop-"):
        plan += [q["id"] for q in BANK["questions"]
                 if q["id"].startswith(prefix)][:1]
    plan += ["code-easy-1", "code-medium-1"]
    return plan


def stage_for(question_id: str) -> str:
    """Return the interview stage a question belongs to."""
    category = ALL_QUESTIONS[question_id]["category"]
    if category == "DSA":
        return "DSA"
    if category in ("DBMS", "Core CS"):
        return "DBMS & Core CS"
    return "Coding"


def public_question(question_id: str) -> dict:
    """Return only the fields a candidate is allowed to see."""
    # Rubric, follow-up and hidden tests stay on the server.
    question = ALL_QUESTIONS[question_id]
    public = {
        "id": question["id"],
        "category": question["category"],
        "difficulty": question["difficulty"],
        "stage": stage_for(question_id),
        "prompt": question["prompt"],
        "is_coding": question_id in CODING_PROBLEMS,
    }
    if public["is_coding"]:
        public["starter_code"] = question["starter_code"]
        public["starter_codes"] = {
            "python": question["starter_code"], **STARTER_CODE}
        public["languages"] = ["python", "javascript", "cpp"]
        public["test_count"] = len(question["tests"])
    return public
