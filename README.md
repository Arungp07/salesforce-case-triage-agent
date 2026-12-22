# Salesforce Case Triage Agent

A small agent built with Python and the Claude API. Given a support case, Claude decides which tools to call
(look up the account, search knowledge articles, create a follow-up task), handles tool failures, and logs every step.

## Features
- Claude tool-use loop with a step limit
- Logs every step; tool failures go back to the model so it can recover
- Eval harness (9 checks across 3 cases)
- Token usage and cost tracking per run
- Mock data or a real Salesforce org

## Run it
```bash
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
set ANTHROPIC_API_KEY=your_key  # Mac/Linux: export ANTHROPIC_API_KEY=your_key
python agent.py C-1001
```
Every model call, tool call and result is written to `agent.log`.

## Layout
- `agent.py` - the tool-use loop, error handling, logging
- `tools.py` - tool functions and the schemas Claude sees (mock data now, Salesforce REST next)
- `data/mock_data.json` - sample accounts, articles and cases

## Next
- Replace mock tools with Salesforce REST calls
- Add an evaluation harness with test cases

<img width="1121" height="661" alt="image" src="https://github.com/user-attachments/assets/3f096f64-ea1b-4952-b955-8a230b221b40" />

<img width="1117" height="666" alt="image" src="https://github.com/user-attachments/assets/4ea5f0b1-1fd3-4ddc-993e-145eec7cc4c0" />

<img width="1110" height="751" alt="image" src="https://github.com/user-attachments/assets/6c8f6f87-6da5-4e72-aa21-774ffaefa9fd" />

## What I learned
- Claude decides which tools to call; my code runs them and returns the results in a loop with a step limit.
- Tool failures are returned to the model as errors, not raised, so the agent can recover (see the C-1003 run).
- Logging every step makes the agent's decisions easy to debug.

## Limitations
- Uses mock data, not a real Salesforce org.
- No automated tests yet.

## Next steps
- Eval harness with test cases (priority rules, no invented account data, one task per case)
- Cost tracking per run
- Real Salesforce REST tools against a Developer Edition org


## Salesforce mode

By default the agent runs on mock data. Set `USE_SALESFORCE=1` to run the same tools against a
Salesforce Developer Edition org through the REST API.

Setup:
1. Create a free Developer Edition org and add fake Accounts and Cases.
2. Add a custom picklist `Account.Tier__c` (Gold / Standard) and a text field `Case.Ref__c` (C-1001, ...).
3. Create an External Client App with the OAuth client credentials flow and the `api` scope.
4. Set `SF_DOMAIN`, `SF_CLIENT_ID` and `SF_CLIENT_SECRET` as environment variables (never commit them).
5. Run: `$env:USE_SALESFORCE="1"; python agent.py C-1001`

The agent looks up the account, searches knowledge articles, and creates a Task on the case:
<img width="1900" height="781" alt="image" src="https://github.com/user-attachments/assets/e9c5cb07-4115-4795-9ffc-cee847db3bba" />

3. Update "Limitations"

Change "Uses mock data, not a real Salesforce org" to: Knowledge search is simple keyword matching (RAG is next).
Change "No automated tests yet" to: Small eval set; keyword checks can be flaky.

4. Update "Next steps" to: RAG with a vector database, an MCP server for the tools, tracing and observability. Remove "Cost tracking" and "Real Salesforce REST tools" from it, since they're done.
