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
        "description": "Search knowledge articles by meaning. Returns up to 3 matching articles with a similarity score. Returns an empty list if nothing is relevant.",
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

# --- create_case: write tool with a per-run limit ---
CREATED_CASES = []
MAX_NEW_CASES = 1  # guardrail: at most one new case per agent run


def _mock_create_case(account, subject, description, parent_case=None):
    return f"C-{2000 + len(CREATED_CASES) + 1}"


_case_backend = _mock_create_case  # Salesforce mode swaps this below


def create_case(account: str, subject: str, description: str, parent_case: str = None) -> dict:
    if len(CREATED_CASES) >= MAX_NEW_CASES:
        raise ValueError("Case limit reached for this run. Do not create more cases.")
    ref = _case_backend(account, subject, description, parent_case)
    CREATED_CASES.append({"ref": ref, "account": account, "subject": subject, "parent": parent_case})
    return {"created": ref, "parent": parent_case}


REGISTRY["create_case"] = create_case
SCHEMAS.append({
    "name": "create_case",
    "description": (
        "Create a NEW follow-up case for engineering when the knowledge base has no fix. "
        "Do NOT use it for the case being triaged (use create_task for that). "
        "Do NOT use it when a knowledge article already solves the problem. "
        "Set parent_case to the id of the case being triaged so the new case is linked to it."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "account": {"type": "string"},
            "subject": {"type": "string"},
            "description": {"type": "string"},
            "parent_case": {"type": "string", "description": "Id of the case being triaged, e.g. C-1004"},
        },
        "required": ["account", "subject", "description"],
    },
})
# --- Salesforce mode: set USE_SALESFORCE=1 to use a real org instead of the mock data ---
import os

if os.environ.get("USE_SALESFORCE") == "1":
    import salesforce_tools as _sf
    _case_backend = _sf.create_case_ref

    _sf.TASKS = TASKS  # share the list of created tasks (evals read it)
    REGISTRY["lookup_account"] = _sf.lookup_account
    REGISTRY["create_task"] = _sf.create_task
    DATA["cases"] = _sf.load_cases()

    # --- RAG: vector search for knowledge articles (set USE_RAG=0 for keyword search) ---
if os.environ.get("USE_RAG", "1") == "1":
    import rag
    REGISTRY["search_knowledge"] = rag.search_knowledge