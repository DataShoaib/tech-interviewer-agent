"""Run candidate code against the hidden test cases.

Languages: Python, JavaScript (Node) and C++. Every language is
stdin/stdout style: read input, print the answer.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile

CODE_TIMEOUT_SECONDS = 5
MAX_OUTPUT_CHARS = 10_000

# How to build/run each language: source file, optional compile
# command, and the run command ({exe} = compiled binary path).
LANGUAGES = {
    "python": {"file": "solution.py", "compile": None,
               "run": [sys.executable, "solution.py"]},
    "javascript": {"file": "solution.js", "compile": None,
                   "run": ["node", "solution.js"]},
    "cpp": {"file": "solution.cpp",
            "compile": ["g++", "-O2", "-std=c++17", "-o", "solution",
                        "solution.cpp"],
            "run": ["./solution"]},
}


def _normalise(text: str) -> str:
    """Trim trailing whitespace so output comparison is fair."""
    lines = [line.rstrip() for line in text.strip().splitlines()]
    return "\n".join(lines)


def _execute(command: list[str], stdin_text: str, cwd: str,
             timeout: float) -> dict:
    """Run one command with a timeout and capture its output."""
    # A separate process with a timeout, never exec() in the server.
    try:
        process = subprocess.run(
            command, input=stdin_text, capture_output=True, text=True,
            timeout=timeout, cwd=cwd,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "stdout": "",
                "stderr": "Time limit exceeded"}
    except FileNotFoundError:
        return {"status": "error", "stdout": "",
                "stderr": f"Runtime not available: {command[0]}"}
    return {
        "status": "ok" if process.returncode == 0 else "error",
        "stdout": process.stdout[:MAX_OUTPUT_CHARS],
        "stderr": process.stderr[:MAX_OUTPUT_CHARS],
    }


def run_one(code: str, stdin_text: str, language: str = "python",
            timeout: float = CODE_TIMEOUT_SECONDS) -> dict:
    """Run the code once with the given input and capture its output."""
    spec = LANGUAGES[language]
    with tempfile.TemporaryDirectory() as tmpdir:
        code_path = os.path.join(tmpdir, spec["file"])
        with open(code_path, "w", encoding="utf-8") as file:
            file.write(code)
        if spec["compile"]:
            built = _execute(spec["compile"], "", tmpdir, timeout)
            if built["status"] != "ok":
                return {"status": "error", "stdout": "",
                        "stderr": "Compile error: " + built["stderr"]}
        return _execute(spec["run"], stdin_text, tmpdir, timeout)


def run_tests(code: str, tests: list[dict], language: str = "python",
              timeout: float = CODE_TIMEOUT_SECONDS) -> dict:
    """Run the code against every test and return pass/fail counts only."""
    results = []
    passed = 0
    for test in tests:
        run = run_one(code, test["input"], language=language,
                      timeout=timeout)
        ok = (run["status"] == "ok"
              and _normalise(run["stdout"]) == _normalise(test["expected"]))
        if ok:
            passed += 1
        # Expected outputs are never returned to the candidate.
        results.append({"passed": ok, "status": run["status"]})
    return {"passed": passed, "total": len(tests), "results": results}
