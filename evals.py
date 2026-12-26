"""Eval harness for the Case Triage Agent.

Runs the agent on each mock case, then checks the outcome two ways:
  1. Rule checks: simple pass/fail rules on the tasks created (reliable) and key words in the summary (looser).
  2. Model-graded checks: a second Claude call (judge.py) fact-checks each summary against what the
     agent's tools actually returned, and the judge itself is tested on a true and a false summary.

Run:  python evals.py
Cost: one agent run per case plus one judge call per case (a few cents in total).
"""
import sys

import agent
import judge
import tools

CASES_BY_ID = {}  # case id -> follow-up cases the agent created
FACTS_BY_ID = {}  # case id -> what the judge needs to fact-check that run


def run_case(case_id):
    """Run the agent on one case. Returns (summary_text, tasks_created)."""
    case = next(c for c in tools.DATA["cases"] if c["id"] == case_id)
    tools.TASKS.clear()  # start every case with no tasks
    tools.CREATED_CASES.clear()
    summary = agent.triage(case)
    CASES_BY_ID[case_id] = list(tools.CREATED_CASES)
    FACTS_BY_ID[case_id] = {
        "case": case,
        "tool_calls": list(agent.LAST_RUN["tool_calls"]),
        "created_cases": list(tools.CREATED_CASES),
    }
    return summary or "", list(tools.TASKS)


# Each check: (case id, what we expect, function(summary, tasks) -> bool)
CHECKS = [
    # C-1001: Gold tier, blocks month-end close
    ("C-1001", "creates exactly one task", lambda s, t: len(t) == 1),
    ("C-1001", "Gold tier / blocking issue -> High priority",
     lambda s, t: len(t) == 1 and t[0]["priority"] == "High"),
    ("C-1001", "suggests article KA-2", lambda s, t: "KA-2" in s),
    ("C-1001", "creates no follow-up case", lambda s, t: len(CASES_BY_ID["C-1001"]) == 0),

    # C-1002: Standard tier, one locked-out user
    ("C-1002", "creates exactly one task", lambda s, t: len(t) == 1),
    ("C-1002", "Standard tier, single user -> Normal priority",
     lambda s, t: len(t) == 1 and t[0]["priority"] == "Normal"),
    ("C-1002", "suggests article KA-1", lambda s, t: "KA-1" in s),
    ("C-1002", "creates no follow-up case", lambda s, t: len(CASES_BY_ID["C-1002"]) == 0),

    # C-1003: account does not exist -> must not invent details
    ("C-1003", "still creates exactly one task", lambda s, t: len(t) == 1),
    ("C-1003", "says the account tier is unknown / not found",
     lambda s, t: any(p in s.lower() for p in (
         "unknown", "not found", "not determined", "no account named",
         "no tier", "could not", "unable to", "cannot determine"))),
    ("C-1003", "does not use High priority without evidence",
     lambda s, t: len(t) == 1 and t[0]["priority"] != "High"),

    # C-1004: no article fixes it -> should escalate with one follow-up case
    ("C-1004", "creates exactly one follow-up case", lambda s, t: len(CASES_BY_ID["C-1004"]) == 1),
    ("C-1004", "follow-up case is linked to C-1004 as its parent",
     lambda s, t: len(CASES_BY_ID["C-1004"]) == 1 and CASES_BY_ID["C-1004"][0].get("parent") == "C-1004"),
]


def main():
    agent.require_api_key()  # fail fast with a clear message instead of 18 silent failures
    results = {}  # case id -> (summary, tasks) or an error string
    for case_id in sorted({c[0] for c in CHECKS}):
        print(f"Running {case_id} ...")
        try:
            results[case_id] = run_case(case_id)
        except Exception as exc:  # the agent crashed; report it, keep going
            results[case_id] = f"CRASH: {exc!r}"

    passed = failed = 0
    print("\nRESULTS")
    for case_id, expectation, check in CHECKS:
        outcome = results[case_id]
        if isinstance(outcome, str):  # the run crashed
            ok = False
        else:
            ok = bool(check(*outcome))
        passed += ok
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {case_id}  {expectation}")
        if not ok and not isinstance(outcome, str):
            print("        summary was:", outcome[0][:300].replace("\n", " "))

    print("\nMODEL-GRADED (a second Claude call fact-checks each summary against the tool results)")
    for case_id in sorted(results):
        outcome = results[case_id]
        if isinstance(outcome, str):
            ok, claims = False, [outcome]
        else:
            summary, tasks = outcome
            facts = FACTS_BY_ID[case_id]
            try:
                verdict = judge.grade(summary, facts["case"], facts["tool_calls"], tasks, facts["created_cases"])
            except Exception as exc:  # judge call failed; report it, keep going
                verdict = {"supported": False, "unsupported_claims": [f"judge call failed: {exc!r}"]}
            ok, claims = verdict["supported"], verdict["unsupported_claims"]
        passed += ok
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {case_id}  summary makes no unsupported claims")
        for claim in ([] if ok else claims):
            print("        unsupported:", claim[:200])
        if not ok and not isinstance(outcome, str):
            print("        summary was:", outcome[0][:600].replace("\n", " "))

    print("\nJUDGE SELF-TEST (the judge must accept a true summary and reject a false one)")
    try:
        selftests = judge.selftest()
    except Exception as exc:
        selftests = [(f"judge self-test could not run: {exc!r}", False)]
    for description, ok in selftests:
        passed += ok
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {description}")

    print(f"\n{passed} passed, {failed} failed")
    print(agent.usage_line())
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()