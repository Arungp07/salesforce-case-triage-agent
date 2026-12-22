"""Check that your program can log in to your Salesforce Developer org.

Needs three environment variables (never put these in a file or in GitHub):
  SF_DOMAIN         your My Domain URL, e.g. https://yourname-dev-ed.develop.my.salesforce.com
  SF_CLIENT_ID      the External Client App consumer key
  SF_CLIENT_SECRET  the External Client App consumer secret

Run:  pip install requests
      python sf_login_test.py
"""
import os
import sys

import requests

for name in ("SF_DOMAIN", "SF_CLIENT_ID", "SF_CLIENT_SECRET"):
    if not os.environ.get(name):
        sys.exit(f"Missing environment variable {name}")

domain = os.environ["SF_DOMAIN"].rstrip("/")

# 1. Get an access token (OAuth client credentials flow)
resp = requests.post(
    f"{domain}/services/oauth2/token",
    data={
        "grant_type": "client_credentials",
        "client_id": os.environ["SF_CLIENT_ID"],
        "client_secret": os.environ["SF_CLIENT_SECRET"],
    },
    timeout=30,
)
print("Token request status:", resp.status_code)
if not resp.ok:
    print("Login failed:", resp.text[:300])
    sys.exit(1)

token = resp.json()
instance = token["instance_url"]
headers = {"Authorization": f"Bearer {token['access_token']}"}  # never print this

# 2. Find the newest REST API version this org supports
versions = requests.get(f"{instance}/services/data/", timeout=30).json()
base = f"{instance}{versions[-1]['url']}"
print("Using API:", versions[-1]["url"])

# 3. Read the Accounts
query = requests.get(
    f"{base}/query",
    params={"q": "SELECT Id, Name FROM Account ORDER BY Name"},
    headers=headers,
    timeout=30,
)
print("Query status:", query.status_code)
if not query.ok:
    print("Query failed:", query.text[:300])
    sys.exit(1)

records = query.json()["records"]
print(f"Found {len(records)} accounts:")
for rec in records:
    print(" -", rec["Name"])
