"""Summarise traces/traces.jsonl: cost, speed and reliability across agent runs.

Run:  python trace_report.py            (all runs)
      python trace_report.py --last 12  (only the most recent 12 runs)
No API calls; it only reads the trace file.
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

TRACE_FILE = Path("traces") / "traces.jsonl"


def load(path: Path) -> list:
    events = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    pass  # skip a damaged line rather than fail the whole report
    return events


def avg(values: list) -> float:
    return sum(values) / len(values) if values else 0.0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--last", type=int, help="only the most recent N runs")
    parser.add_argument("--file", default=str(TRACE_FILE))
    args = parser.parse_args()

    path = Path(args.file)
    if not path.exists():
        print(f"No trace file at {path}. Run the agent first (python agent.py C-1001).")
        return 1

    events = load(path)
    order = []  # run ids in the order they started
    for e in events:
        if e.get("event") == "run_start" and e["run_id"] not in order:
            order.append(e["run_id"])
    if args.last:
        order = order[-args.last:]
    keep = set(order)
    events = [e for e in events if e.get("run_id") in keep]

    ends = [e for e in events if e["event"] == "run_end"]
    if not ends:
        print("No finished runs in the trace file.")
        return 1

    print(f"RUNS: {len(ends)} finished ({len(order) - len(ends)} unfinished)")
    outcomes = defaultdict(int)
    for e in ends:
        outcomes[e["outcome"]] += 1
    print("  outcomes: " + ", ".join(f"{k}={v}" for k, v in sorted(outcomes.items())))
    print(f"  average steps per run:  {avg([e['steps'] for e in ends]):.1f}")
    print(f"  average cost per run:   ${avg([e['cost_usd'] for e in ends]):.4f}")
    print(f"  total cost:             ${sum(e['cost_usd'] for e in ends):.4f}")
    print(f"  average run time:       {avg([e['duration_ms'] for e in ends]) / 1000:.1f}s")

    print("\nBY CASE")
    by_case = defaultdict(list)
    for e in ends:
        by_case[e["case_id"]].append(e)
    for case_id, runs in sorted(by_case.items()):
        print(f"  {case_id}: {len(runs)} runs, avg ${avg([r['cost_usd'] for r in runs]):.4f}, "
              f"avg {avg([r['steps'] for r in runs]):.1f} steps")

    models = [e for e in events if e["event"] == "model_call"]
    print(f"\nMODEL CALLS: {len(models)}, average latency {avg([m['latency_ms'] for m in models]) / 1000:.1f}s")
    for step in sorted({m["step"] for m in models}):
        group = [m for m in models if m["step"] == step]
        print(f"  step {step}: {len(group)} calls, avg input {avg([m['input_tokens'] for m in group]):.0f} tokens, "
              f"avg cost ${avg([m['cost_usd'] for m in group]):.4f}")

    tool_calls = [e for e in events if e["event"] == "tool_call"]
    print(f"\nTOOLS: {len(tool_calls)} calls")
    by_tool = defaultdict(list)
    for t in tool_calls:
        by_tool[t["tool"]].append(t)
    print(f"  {'tool':18} {'calls':>5} {'errors':>6} {'avg ms':>8} {'max ms':>8}")
    for name, calls in sorted(by_tool.items(), key=lambda kv: -avg([c["latency_ms"] for c in kv[1]])):
        errors = sum(c["is_error"] for c in calls)
        print(f"  {name:18} {len(calls):>5} {errors:>6} {avg([c['latency_ms'] for c in calls]):>8.0f} "
              f"{max(c['latency_ms'] for c in calls):>8}")

    failed = [t for t in tool_calls if t["is_error"]]
    if failed:
        print("\nTOOL ERRORS")
        for t in failed:
            print(f"  run {t['run_id']} step {t['step']} {t['tool']}: {t['result'][:100]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
