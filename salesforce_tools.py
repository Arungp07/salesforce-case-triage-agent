"""Salesforce versions of the agent's tools (REST API + OAuth client credentials).

Used only when USE_SALESFORCE=1 (see the block to add at the bottom of tools.py).
Needs environment variables: SF_DOMAIN, SF_CLIENT_ID, SF_CLIENT_SECRET.
Never put those values in a file or in GitHub.

Org setup this file assumes:
  - Account.Tier__c  (picklist: Gold / Standard)
  - Case.Ref__c      (text field holding C-1001, C-1002, ...)
"""
import os

import requests

TASKS = []  # tools.py replaces this with its shared list of created tasks
TASK_PREFIX = "[Triage Agent] "  # makes test tasks easy to find and delete

_session = {"token": None, "api": None}


def _login():
    """Get an access token with the OAuth client credentials flow."""
    domain = os.environ["SF_DOMAIN"].rstrip("/")
    resp = requests.post(
        f"{domain}/services/oauth2/token",
        data={
            "grant_type": "client_credentials",
            "client_id": os.environ["SF_CLIENT_ID"],
            "client_secret": os.environ["SF_CLIENT_SECRET"],
        },
        timeout=30,
    )
    if not resp.ok:
        raise RuntimeError(f"Salesforce login failed ({resp.status_code}): {resp.text[:200]}")
    body = resp.json()
    _session["token"] = body["access_token"]
    _session["api"] = f"{body['instance_url']}/services/data/latest"


def _request(method, path, **kwargs):
    """Call the REST API. Logs in first, and once more if the token has expired."""
    for attempt in (1, 2):
        if not _session["token"]:
            _login()
        resp = requests.request(
            method,
            f"{_session['api']}{path}",
            headers={"Authorization": f"Bearer {_session['token']}"},
            timeout=30,
            **kwargs,
        )
        if resp.status_code == 401 and attempt == 1:
            _session["token"] = None  # expired: log in again and retry once
            continue
        if not resp.ok:
            raise RuntimeError(f"Salesforce error {resp.status_code}: {resp.text[:300]}")
        return resp.json()


def _esc(value: str) -> str:
    """Escape a value for use inside a SOQL string literal."""
    return str(value).replace("\\", "\\\\").replace("'", "\\'")


def _soql(query: str) -> list:
    return _request("GET", "/query", params={"q": query})["records"]


def lookup_account(name: str) -> dict:
    rows = _soql(
        "SELECT Id, Name, Tier__c, Owner.Name, "
        "(SELECT Id FROM Cases WHERE IsClosed = false) "
        f"FROM Account WHERE Name = '{_esc(name)}' LIMIT 1"
    )
    if not rows:
        raise ValueError(f"No account named '{name}'")
    acct = rows[0]
    cases = acct.get("Cases") or {}
    return {
        "id": acct["Id"],
        "name": acct["Name"],
        "tier": acct.get("Tier__c") or "Unknown",
        "open_cases": cases.get("totalSize", 0),
        "owner": (acct.get("Owner") or {}).get("Name"),
    }


def create_task(case_id: str, subject: str, priority: str) -> dict:
    if priority not in ("High", "Normal", "Low"):
        raise ValueError("priority must be High, Normal or Low")
    rows = _soql(f"SELECT Id FROM Case WHERE Ref__c = '{_esc(case_id)}' LIMIT 1")
    if not rows:
        raise ValueError(f"No case with reference '{case_id}'")
    created = _request(
        "POST",
        "/sobjects/Task",
        json={
            "Subject": (TASK_PREFIX + subject)[:255],
            "Priority": priority,
            "WhatId": rows[0]["Id"],
        },
    )
    task = {"id": created["id"], "case_id": case_id, "subject": subject, "priority": priority}
    TASKS.append(task)
    return task


def load_cases() -> list:
    """Read the cases from the org in the same shape as the mock data file."""
    rows = _soql(
        "SELECT Ref__c, Subject, Description, Account.Name, SuppliedCompany "
        "FROM Case WHERE Ref__c != null ORDER BY Ref__c"
    )
    return [
        {
            "id": r["Ref__c"],
            "account": (r.get("Account") or {}).get("Name") or r.get("SuppliedCompany") or "(no account)",
            "subject": r["Subject"],
            "description": r.get("Description") or "",
        }
        for r in rows
    ]

def create_case_ref(account, subject, description, parent_case=None):
    import new_case
    ref, _ = new_case.create_case(account, subject, description, parent_case=parent_case)
    return ref

REGISTRY = {"lookup_account": lookup_account, "create_task": create_task}
