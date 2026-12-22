"""Tool implementations. Mock mode reads data/mock_data.json.
Switch to Salesforce later by implementing the same functions with the REST API."""
import json
import pathlib

DATA = json.loads((pathlib.Path(__file__).parent / "data" / "mock_data.json").read_text())
TASKS = []  # tasks created during a run


def lookup_account(name: str) -> dict:
    for a in DATA["accounts"]:
        if a["name"].lower() == name.lower():
            return a
    raise ValueError(f"No account named '{name}'")


def search_knowledge(query: str) -> list:
    words = [w for w in query.lower().split() if len(w) > 3]
    hits = [
        art for art in DATA["articles"]
        if any(w in (art["title"] + " " + art["body"]).lower() for w in words)
    ]
    return hits[:3]


def create_task(case_id: str, subject: str, priority: str) -> dict:
    if priority not in ("High", "Normal", "Low"):
        raise ValueError("priority must be High, Normal or Low")
    task = {"id": f"T-{len(TASKS) + 1}", "case_id": case_id, "subject": subject, "priority": priority}
    TASKS.append(task)
    return task


REGISTRY = {
    "lookup_account": lookup_account,
    "search_knowledge": search_knowledge,
    "create_task": create_task,
}

# Tool definitions Claude sees
SCHEMAS = [
    {
        "name": "lookup_account",
        "description": "Find a customer account by exact name. Returns tier, open case count and owner.",
        "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    },
    {
        "name": "search_knowledge",
        "description": "Search knowledge articles by keywords. Returns up to 3 matching articles.",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
    {
        "name": "create_task",
        "description": "Create a follow-up task on a case. Priority must be High, Normal or Low.",
        "input_schema": {
            "type": "object",
            "properties": {
                "case_id": {"type": "string"},
                "subject": {"type": "string"},
                "priority": {"type": "string", "enum": ["High", "Normal", "Low"]},
            },
            "required": ["case_id", "subject", "priority"],
        },
    },
]
# --- Salesforce mode: set USE_SALESFORCE=1 to use a real org instead of the mock data ---
import os

if os.environ.get("USE_SALESFORCE") == "1":
    import salesforce_tools as _sf

    _sf.TASKS = TASKS  # share the list of created tasks (evals read it)
    REGISTRY["lookup_account"] = _sf.lookup_account
    REGISTRY["create_task"] = _sf.create_task
    DATA["cases"] = _sf.load_cases()