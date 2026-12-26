"""Salesforce Case Triage Agent: Claude + tool use loop with logging, error handling and tracing."""
import json
import logging
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import anthropic

import tools

MODEL = "claude-sonnet-5-5"  # change if your account uses another model
MAX_STEPS = 8

# Price in USD per million tokens (Sonnet 5.5: $2 in / $10 out). Check Anthropic's pricing page.
PRICE_IN, PRICE_OUT = 2.00, 10.00
USAGE = {"calls": 0, "input": 0, "output": 0}
# Tool calls and results of the most recent triage() run. The evals read this to fact-check summaries.
LAST_RUN = {"tool_calls": []}

# Tracing: one JSON line per event in traces/traces.jsonl. Set TRACING=0 to turn it off.
TRACING = os.environ.get("TRACING", "1") == "1"
TRACE_FILE = Path("traces") / "traces.jsonl"

SYSTEM = (
    "You triage customer support cases. Look up the account, search the knowledge base, "
    "then create exactly one follow-up task with a priority. Gold tier or business-blocking "
    "issues are High. Finish with a short triage summary: account tier, suggested article, task created. "
    "In the summary state only what the tools returned or what you did. Describe the task by its subject "
    "and priority. Tasks have no assignee, so never say who will do the task or whom it is addressed to."
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("agent.log")],
)
log = logging.getLogger("agent")


def cost_usd(input_tokens: int, output_tokens: int) -> float:
    return (input_tokens * PRICE_IN + output_tokens * PRICE_OUT) / 1_000_000


def require_api_key() -> None:
    """Stop with a clear message if the API key is missing, before any run starts."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit(
            "ANTHROPIC_API_KEY is not set, so nothing was run.\n"
            'PowerShell, this window only:  $env:ANTHROPIC_API_KEY = "your-key"\n'
            'PowerShell, permanently:       setx ANTHROPIC_API_KEY "your-key"  (then reopen the terminal)'
        )


def usage_line() -> str:
    cost = cost_usd(USAGE["input"], USAGE["output"])
    return (f"Usage: {USAGE['calls']} API calls, {USAGE['input']} input tokens, "
            f"{USAGE['output']} output tokens, about ${cost:.4f}")


def trace(event: str, **fields) -> None:
    """Append one JSON line to the trace file. Never raises: tracing must not break the agent."""
    if not TRACING:
        return
    record = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "event": event, **fields}
    try:
        TRACE_FILE.parent.mkdir(exist_ok=True)
        with open(TRACE_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except OSError as exc:
        log.warning("could not write trace: %s", exc)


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

    LAST_RUN["tool_calls"] = []
    run_id = uuid.uuid4().hex[:8]
    started = time.perf_counter()
    run_input = run_output = steps_used = 0
    outcome, summary, error = "max_steps", "Stopped: too many steps without a final answer.", None
    trace("run_start", run_id=run_id, case_id=case["id"], model=MODEL)

    try:
        for step in range(1, MAX_STEPS + 1):
            steps_used = step
            t0 = time.perf_counter()
            resp = client.messages.create(
                model=MODEL, max_tokens=1024, system=SYSTEM,
                tools=tools.SCHEMAS, messages=messages,
            )
            latency_ms = round((time.perf_counter() - t0) * 1000)
            in_tok, out_tok = resp.usage.input_tokens, resp.usage.output_tokens
            USAGE["calls"] += 1
            USAGE["input"] += in_tok
            USAGE["output"] += out_tok
            run_input += in_tok
            run_output += out_tok
            log.info("step %d stop_reason=%s", step, resp.stop_reason)
            trace("model_call", run_id=run_id, step=step, stop_reason=resp.stop_reason,
                  input_tokens=in_tok, output_tokens=out_tok,
                  cost_usd=round(cost_usd(in_tok, out_tok), 6), latency_ms=latency_ms)
            if resp.stop_reason != "tool_use":
                outcome = "done"
                summary = "".join(b.text for b in resp.content if b.type == "text")
                break

            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for block in resp.content:
                if block.type == "tool_use":
                    log.info("call %s %s", block.name, json.dumps(block.input))
                    t1 = time.perf_counter()
                    content, is_error = run_tool(block.name, block.input)
                    tool_ms = round((time.perf_counter() - t1) * 1000)
                    LAST_RUN["tool_calls"].append({"tool": block.name, "args": block.input,
                                                   "is_error": is_error, "result": content})
                    log.info("result error=%s %s", is_error, content[:200])
                    trace("tool_call", run_id=run_id, step=step, tool=block.name,
                          args=block.input, is_error=is_error, latency_ms=tool_ms,
                          result=content[:500])
                    results.append({
                        "type": "tool_result", "tool_use_id": block.id,
                        "content": content, "is_error": is_error,
                    })
            messages.append({"role": "user", "content": results})
    except Exception as exc:  # noqa: BLE001 - record the failure, then let it propagate
        outcome, error = "error", repr(exc)
        raise
    finally:
        trace("run_end", run_id=run_id, case_id=case["id"], outcome=outcome, steps=steps_used,
              input_tokens=run_input, output_tokens=run_output,
              cost_usd=round(cost_usd(run_input, run_output), 6),
              duration_ms=round((time.perf_counter() - started) * 1000),
              error=error, summary=summary[:500])
    return summary


if __name__ == "__main__":
    require_api_key()
    case_id = sys.argv[1] if len(sys.argv) > 1 else "C-1001"
    case = next((c for c in tools.DATA["cases"] if c["id"] == case_id), None)
    if case is None:
        log.error("case %s not found", case_id)
        print(f"Case {case_id} not found. Try C-1001 or C-1002.")
        sys.exit(1)
    print(triage(case))
    print("Tasks created:", tools.TASKS)
    print("Cases created:", tools.CREATED_CASES)
    print(usage_line())