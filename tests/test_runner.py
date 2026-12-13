from app import runner

TESTS = [
    {"input": "5\n1 2 3 4 5\n", "expected": "15"},
    {"input": "3\n-1 0 1\n", "expected": "0"},
]

GOOD_CODE = """
import sys
data = list(map(int, sys.stdin.read().split()))
print(sum(data[1:]))
"""

WRONG_CODE = "print(999)\n"
LOOP_CODE = "while True:\n    pass\n"
SYNTAX_ERROR_CODE = "def broken(:\n"


def test_runner_passes_correct_code():
    result = runner.run_tests(GOOD_CODE, TESTS)
    assert result["passed"] == 2
    assert result["total"] == 2




def test_runner_times_out_infinite_loop():
    result = runner.run_tests(LOOP_CODE, TESTS[:1], timeout=1)
    assert result["passed"] == 0
    assert result["results"][0]["status"] == "timeout"





JS_CODE = """
const data = require('fs').readFileSync(0, 'utf8').trim().split(/\\s+/).map(Number);
console.log(data.slice(1).reduce((a, b) => a + b, 0));
"""

CPP_CODE = """
#include <bits/stdc++.h>
using namespace std;
int main() {
    int n, x;
    long long sum = 0;
    if (!(cin >> n)) return 0;
    for (int i = 0; i < n; i++) { cin >> x; sum += x; }
    cout << sum << "\\n";
    return 0;
}
"""


def test_runner_supports_javascript_and_cpp():
    # Same problem, same tests, candidate's choice of language.
    assert runner.run_tests(JS_CODE, TESTS, language="javascript")["passed"] == 2
    assert runner.run_tests(CPP_CODE, TESTS, language="cpp")["passed"] == 2
