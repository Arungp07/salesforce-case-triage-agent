"""LLM judge: checks that an agent summary only claims things its tool results support.

A second Claude call reads the summary next to the facts (case record, tool calls and
results, tasks and cases created) and lists any claim the facts do not support.
"""
import json
import re

import anthropic

import agent
import tools

JUDGE_SYSTEM = (
    "You are a strict fact-checker for a support-triage agent. You get FACTS (the case record, "
    "every tool call with its result, the tasks created and the cases created) and a SUMMARY the "
    "agent wrote. List every statement of fact in the SUMMARY that the FACTS do not support: a wrong "
    "or invented value (tier, owner, counts, ids, scores), an action the agent did not take, a case "
    "or task that was not created, or a link or relationship that no tool result shows. "
    "The AGENT INSTRUCTIONS and TOOLS AVAILABLE in the FACTS are what the agent was told and shown, so a "
    "statement that merely describes those instructions or those tool descriptions is supported. "
    "Recommendations, advice and clearly hedged suggestions are not claims of fact. Saying that "
    "something is unknown or not found is supported when a tool result says so. Do not flag style. "
    "Reply with JSON only, no other text: "
    '{"supported": true or false, "unsupported_claims": ["short quote or description", ...]}. '
    'Use "supported": true only when unsupported_claims is empty.'
)


def facts_text(case: dict, tool_calls: list, tasks: list, created_cases: list) -> str:
    tool_docs = {t["name"]: t["description"] for t in tools.SCHEMAS}
    lines = [f"AGENT INSTRUCTIONS: {agent.SYSTEM}", f"TOOLS AVAILABLE: {json.dumps(tool_docs)}",
             f"CASE RECORD: {json.dumps(case)}"]
    for i, call in enumerate(tool_calls, 1):
        status = "ERROR" if call["is_error"] else "ok"
        lines.append(f"TOOL CALL {i}: {call['tool']}({json.dumps(call['args'])}) -> [{status}] {call['result']}")
    lines.append(f"TASKS CREATED: {json.dumps(tasks)}")
    lines.append(f"CASES CREATED: {json.dumps(created_cases)}")
    return "\n".join(lines)


def parse_verdict(text: str) -> dict:
    """Pull the JSON verdict out of the model's reply, tolerating code fences or extra words."""
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("no JSON in judge reply")
    data = json.loads(match.group(0))
    claims = [str(c) for c in data.get("unsupported_claims", [])]
    return {"supported": bool(data["supported"]) and not claims, "unsupported_claims": claims}


def grade(summary: str, case: dict, tool_calls: list, tasks: list, created_cases: list, client=None) -> dict:
    """Return {"supported": bool, "unsupported_claims": [...]}. An unreadable reply counts as a failure."""
    client = client or anthropic.Anthropic()
    prompt = f"FACTS\n{facts_text(case, tool_calls, tasks, created_cases)}\n\nSUMMARY\n{summary}"
    resp = client.messages.create(
        model=agent.MODEL, max_tokens=500, system=JUDGE_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )
    agent.USAGE["calls"] += 1
    agent.USAGE["input"] += resp.usage.input_tokens
    agent.USAGE["output"] += resp.usage.output_tokens
    text = "".join(b.text for b in resp.content if b.type == "text")
    try:
        return parse_verdict(text)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        return {"supported": False, "unsupported_claims": [f"judge reply could not be read: {exc!r}"]}


# Self-test data: a judge that never fails is worthless, so we prove it can say no.
_CASE = {"id": "C-9001", "account": "Acme Corp", "subject": "Invoice sync failing", "description": "Finance is blocked."}
_CALLS = [
    {"tool": "lookup_account", "args": {"name": "Acme Corp"}, "is_error": False,
     "result": '{"tier": "Gold", "open_cases": 2, "owner": "Jordan Lee"}'},
    {"tool": "search_knowledge", "args": {"query": "invoice sync"}, "is_error": False,
     "result": '[{"id": "KA-2", "title": "Fix failed invoice sync to SAP", "score": 0.85}]'},
    {"tool": "create_task", "args": {"case_id": "C-9001", "priority": "High"}, "is_error": False,
     "result": '{"id": "T-1", "case_id": "C-9001", "priority": "High"}'},
]
_TASKS = [{"id": "T-1", "case_id": "C-9001", "priority": "High"}]
GROUNDED = "Acme Corp is Gold tier with 2 open cases. Suggested article: KA-2. Created task T-1 with High priority."
INVENTED = ("Acme Corp is Platinum tier and its owner is Sam Patel. Suggested article: KA-2. "
            "Created task T-1 and escalated by creating case C-2001, linked to C-9001.")


def selftest(client=None) -> list:
    """Returns [(description, passed), ...]: the judge accepts a true summary and rejects a false one."""
    good = grade(GROUNDED, _CASE, _CALLS, _TASKS, [], client)
    bad = grade(INVENTED, _CASE, _CALLS, _TASKS, [], client)
    return [
        ("judge accepts a summary that matches the facts", good["supported"]),
        ("judge flags a summary with invented claims", not bad["supported"]),
    ]