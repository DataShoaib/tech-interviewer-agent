"""Seed one demo session so the panel is never empty on first open."""

from __future__ import annotations

from . import questions

DEMO_NAME = "Demo Candidate"
DEMO_EMAIL = "demo.candidate@example.com"
DEMO_COLLEGE = "Sample Institute of Technology"

# Demo answers: (main answer, follow-up answer) per question.
DEMO_ANSWERS = {
    "dsa-easy-1": (
        "An array stores elements in contiguous memory, while a linked "
        "list is made of nodes connected by pointers. Arrays give O(1) "
        "random access using the index, but inserting or deleting in the "
        "middle means shifting elements, which is costly. In a linked "
        "list, insert and delete are cheap once you reach the node, but "
        "access is O(n). I prefer an array when I need fast index "
        "access, and a linked list when there are frequent insertions.",
        "Linked list wins, because inserting at the head is O(1) — just "
        "point the new node to the old head. In an array every element "
        "has to shift one position.",
    ),
    "dsa-medium-1": (
        "A hash map uses a hash function to convert the key into an "
        "index in a bucket array. A collision happens when two "
        "different keys produce the same index. It is handled by "
        "keeping a small list of entries inside each bucket and "
        "searching that list. Average lookup is O(1) because we jump "
        "straight to the bucket.",
        "If many keys land in the same bucket, searching that bucket's "
        "list becomes linear, so in the worst case it behaves like O(n).",
    ),
    "dsa-hard-1": (
        "Sliding window maintains a window over a contiguous subarray. "
        "We expand the right pointer to include elements and shrink "
        "from the left when the condition breaks, instead of "
        "recomputing every subarray from scratch. This brings O(n^2) "
        "down to O(n). It works well for problems like longest "
        "substring or subarray sum with positive numbers.",
        "Longest subarray with sum at most K: expand the right pointer "
        "adding numbers, and while the sum exceeds K, shrink from the "
        "left. Track the maximum window length seen.",
    ),
    "dbms-1": (
        "A primary key uniquely identifies each row in its own table "
        "and it cannot be null. A foreign key is a column that "
        "references the primary key of another table. It enforces "
        "referential integrity, so you cannot insert an order for a "
        "customer who does not exist.",
        "Yes. An orders table can have customer_id referencing the "
        "customers table and product_id referencing the products table.",
    ),
    "dbms-2": (
        "Normalization organizes tables to reduce redundancy and "
        "update anomalies. 1NF means atomic values, no repeating "
        "groups in a cell. 2NF removes partial dependency, where a "
        "column depends on only part of a composite key. The next "
        "normal form removes dependencies between non-key columns, "
        "though I do not remember its exact definition.",
        "For read-heavy reports, joining many tables is slow, so we "
        "may deliberately duplicate some data to make reads faster.",
    ),
    "os-1": (
        "A process has its own memory space, while threads of the same "
        "process share memory. Threads are lightweight, so creation "
        "and context switch are cheaper than processes. The risk is "
        "that a crash in one thread can bring down the whole process, "
        "and shared data needs synchronization to avoid race "
        "conditions.",
        "Race conditions appear and disappear depending on timing, so "
        "the bug may not reproduce when you try to debug it.",
    ),
    "net-1": (
        "TCP is connection-oriented and reliable — it uses "
        "acknowledgements and retransmission so data arrives complete "
        "and in order. UDP is connectionless with no guarantee of "
        "delivery, but it has lower overhead and latency. UDP is "
        "better for live streaming and gaming, where a dropped packet "
        "is better than a delayed one.",
        "A file must arrive complete and in order; missing bytes "
        "would corrupt it, so TCP's reliability is needed.",
    ),
    "oop-1": (
        "Encapsulation means bundling data and methods together "
        "inside a class and hiding the internal state. Fields are "
        "kept private and accessed through getters and setters, so "
        "outside code uses a controlled interface. This way the "
        "internal implementation can change without breaking the "
        "code that uses the class.",
        "Encapsulation hides data inside a class; abstraction hides "
        "complexity by showing only what an object does, not how.",
    ),
}

# Fixed demo grades: (score out of 10, feedback) per concept question.
DEMO_GRADES = {
    "dsa-easy-1": (10.0, "Covers memory layout, access cost and use cases."),
    "dsa-medium-1": (9.0, "Clear hashing and collision explanation."),
    "dsa-hard-1": (9.0, "Correct sliding-window reasoning with complexity."),
    "dbms-1": (9.0, "Keys and referential integrity explained well."),
    "dbms-2": (7.0, "1NF and 2NF correct; 3NF definition missing."),
    "os-1": (9.0, "Process/thread trade-offs covered with risks."),
    "net-1": (9.0, "TCP vs UDP with the right use cases."),
    "oop-1": (8.0, "Encapsulation clear; abstraction contrast brief."),
}

# Demo code with its hidden-test result: (code, passed, total).
DEMO_CODING = {
    "code-easy-1": (
        "import sys\n\n"
        "def solve():\n"
        "    data = list(map(int, sys.stdin.read().split()))\n"
        "    print(sum(data[1:]))\n\n"
        "solve()\n",
        3, 3,
    ),
    "code-medium-1": (
        "import sys\n\n"
        "def solve():\n"
        "    data = list(map(int, sys.stdin.read().split()))\n"
        "    values = sorted(set(data[1:]), reverse=True)\n"
        "    print(values[1])\n\n"
        "solve()\n",
        2, 3,
    ),
}


def seed_demo_session(db) -> str | None:
    """Insert the demo session only when no sessions exist yet."""
    if db.count_sessions() > 0:
        return None

    plan = questions.build_round_plan()
    session_id = db.create_session(
        DEMO_NAME, DEMO_EMAIL, DEMO_COLLEGE, "Fresher SDE",
        plan, "awaiting_answer", is_demo=True,
    )

    for question_id in plan:
        question = questions.ALL_QUESTIONS[question_id]
        if question_id in questions.CODING_PROBLEMS:
            code, passed, total = DEMO_CODING[question_id]
            score = round(question["max_score"] * passed / total, 1)
            db.save_coding_result(session_id, question_id, code,
                                  passed, total, score,
                                  question["max_score"])
        else:
            answer, followup = DEMO_ANSWERS[question_id]
            # Fixed demo grade, so seeding never calls an LLM.
            score, feedback = DEMO_GRADES[question_id]
            evidence = [f"Covered: {point['point']}"
                        for point in question["rubric"]]
            db.save_answer(
                session_id, question_id, question["category"],
                answer, followup, score, question["max_score"],
                evidence, feedback,
                followup_question=question["follow_up"],
            )

    db.update_session(session_id, len(plan), "done")
    return session_id
