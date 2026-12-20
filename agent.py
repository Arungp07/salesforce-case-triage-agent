"""Salesforce Case Triage Agent: Claude + tool use loop with logging and error handling."""
import json
import logging
import sys

import anthropic

import tools

MODEL = "claude-sonnet-5-5"  # change if your account uses another model
MAX_STEPS = 8

SYSTEM = (
    "You triage customer support cases. Look up the account, search the knowledge base, "
    "then create exactly one follow-up task with a priority. Gold tier or business-blocking "
    "issues are High. Finish with a short triage summary: account tier, suggested article, task created."
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("agent.log")],
)
log = logging.getLogger("agent")


def run_tool(name: str, args: dict):
    """Run a tool; return (content, is_error). Never raises, so the agent can recover."""
    try:
        result = tools.REGISTRY[name](**args)
        return json.dumps(result), False
    except Exception as exc:  # noqa: BLE001 - report any failure back to the model
        log.warning("tool %s failed: %s", name, exc)
        return f"Error: {exc}", True


def triage(case: dict) -> str:
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    messages = [{
        "role": "user",
        "content": f"Case {case['id']} for account {case['account']}\n"
                   f"Subject: {case['subject']}\nDescription: {case['description']}",
    }]
    for step in range(1, MAX_STEPS + 1):
        resp = client.messages.create(
            model=MODEL, max_tokens=1024, system=SYSTEM,
            tools=tools.SCHEMAS, messages=messages,
        )
        log.info("step %d stop_reason=%s", step, resp.stop_reason)
        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text")

        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for block in resp.content:
            if block.type == "tool_use":
                log.info("call %s %s", block.name, json.dumps(block.input))
                content, is_error = run_tool(block.name, block.input)
                log.info("result error=%s %s", is_error, content[:200])
                results.append({
                    "type": "tool_result", "tool_use_id": block.id,
                    "content": content, "is_error": is_error,
                })
        messages.append({"role": "user", "content": results})
    return "Stopped: too many steps without a final answer."


if __name__ == "__main__":
    case_id = sys.argv[1] if len(sys.argv) > 1 else "C-1001"
    case = next((c for c in tools.DATA["cases"] if c["id"] == case_id), None)
    if case is None:
        log.error("case %s not found", case_id)
        print(f"Case {case_id} not found. Try C-1001 or C-1002.")
        sys.exit(1)
    print(triage(case))
    print("Tasks created:", tools.TASKS)
