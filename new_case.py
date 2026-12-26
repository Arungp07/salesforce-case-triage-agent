"""Create a support case in your Salesforce Developer org from the command line.

Usage (PowerShell, after setting SF_DOMAIN, SF_CLIENT_ID, SF_CLIENT_SECRET):
  python new_case.py "Acme Corp" "Dashboard is slow" "Takes over a minute to load since Monday."
  python new_case.py --company "Initech" "Cannot log in" "Account locked."   # no matching Account record
  python new_case.py --parent C-1004 "Acme Corp" "Scanner crash" "Follow-up."  # link to a parent case

It gives the case the next free Ref (C-1004, C-1005, ...) so the agent can find it:
  $env:USE_SALESFORCE="1"; python agent.py C-1004
"""
import os
import sys

import requests


def login():
    r = requests.post(
        f"{os.environ['SF_DOMAIN']}/services/oauth2/token",
        data={
            "grant_type": "client_credentials",
            "client_id": os.environ["SF_CLIENT_ID"],
            "client_secret": os.environ["SF_CLIENT_SECRET"],
        },
        timeout=30,
    )
    r.raise_for_status()
    body = r.json()
    return body["access_token"], body["instance_url"]


def esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("'", "\\'")


def query(token, base, soql):
    r = requests.get(f"{base}/query", params={"q": soql}, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    r.raise_for_status()
    return r.json()["records"]


def create_case(account, subject, description, company=None, parent_case=None):
    """Create a case and return (ref, salesforce_id). Raises ValueError for bad input,
    so the agent gets a normal tool error instead of the whole run exiting."""
    token, instance = login()
    base = f"{instance}/services/data/latest"

    fields = {"Subject": subject, "Description": description, "Status": "New", "Origin": "Web"}
    if company:
        fields["SuppliedCompany"] = company  # case with no Account record
    else:
        rows = query(token, base, f"SELECT Id FROM Account WHERE Name = '{esc(account)}' LIMIT 1")
        if not rows:
            raise ValueError(f"No account named '{account}'. Use --company to create a case without an account.")
        fields["AccountId"] = rows[0]["Id"]

    if parent_case:  # check the parent exists BEFORE creating anything
        rows = query(token, base, f"SELECT Id FROM Case WHERE Ref__c = '{esc(parent_case)}' LIMIT 1")
        if not rows:
            raise ValueError(f"No parent case with reference '{parent_case}'. No case was created.")
        fields["ParentId"] = rows[0]["Id"]

    last = query(token, base, "SELECT Ref__c FROM Case WHERE Ref__c LIKE 'C-%' ORDER BY Ref__c DESC LIMIT 1")
    next_num = int(last[0]["Ref__c"].split("-")[1]) + 1 if last else 1001
    fields["Ref__c"] = f"C-{next_num}"

    r = requests.post(f"{base}/sobjects/Case", json=fields, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    if r.status_code >= 300:
        raise RuntimeError(f"Salesforce refused the case ({r.status_code}): {r.text[:300]}")
    return fields["Ref__c"], r.json()["id"]


def main(argv):
    company = None
    parent = None
    while argv and argv[0] in ("--company", "--parent"):
        if len(argv) < 2:
            sys.exit(__doc__)
        if argv[0] == "--company":
            company = argv[1]
        else:
            parent = argv[1]
        argv = argv[2:]
    if len(argv) < 2 + (0 if company else 1):
        sys.exit(__doc__)
    if company:
        account, subject, description = None, argv[0], argv[1]
    else:
        account, subject, description = argv[0], argv[1], argv[2] if len(argv) > 2 else ""
    try:
        ref, case_id = create_case(account, subject, description, company, parent)
    except (ValueError, RuntimeError) as e:
        sys.exit(str(e))
    print(f"Created case {ref} (Salesforce Id {case_id})" + (f", parent {parent}" if parent else ""))
    print(f'Run the agent:  $env:USE_SALESFORCE="1"; python agent.py {ref}')


if __name__ == "__main__":
    main(sys.argv[1:])