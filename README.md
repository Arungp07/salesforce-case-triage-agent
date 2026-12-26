# Salesforce Case Triage Agent

A small agent built with Python and the Claude API. Given a support case, Claude decides which tools to call
(look up the account, search knowledge articles, create a follow-up task), handles tool failures, and logs every step.

## Features
- Claude tool-use loop with a step limit
- Logs every step; tool failures go back to the model so it can recover
- Eval harness: 19 checks: 13 rule-based, 4 model-graded (an LLM judge fact-checks each summary), 2 judge self-tests
- Token usage and cost tracking per run
- Mock data or a real Salesforce org
- Retrieval over a vector database (Chroma), measured against keyword search
- A guarded write action: `create_case` has a per-run limit and evals for when it should and shouldn't fire
- MCP server exposing the agent's tools to any MCP client, with its own evals

## Retrieval (RAG)

`search_knowledge` finds articles by meaning, not keywords. Articles are embedded and stored in a local Chroma vector database (`rag.py`). A minimum similarity score keeps unrelated questions from returning a wrong article.

I measured it on 14 questions written in different words from the articles (`python retrieval_evals.py`, free, no API calls):

| | Top-1 correct | Top-3 correct |
|---|---|---|
| Keyword search | 5/14 | 11/14 |
| Vector search | 14/14 | 14/14 |

Out-of-scope questions: 3 of 4 correctly rejected. The miss ("handheld scanner app freezes...") returned a weak wrong article (score 0.304), because the lowest correct match in this set scores 0.301, so one score cutoff can't separate the two. In practice the agent reads the article and rejects it. A reranking step would be the proper fix.

Caveat: this is a small, self-written corpus of 14 short articles, so it shows the approach works, not how it scales. Set `USE_RAG=0` to switch back to keyword search.

## Run it
```bash
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
$env:ANTHROPIC_API_KEY="your_key"   # Mac/Linux: export ANTHROPIC_API_KEY=your_key
python agent.py C-1001
python evals.py        # 9 checks across 3 cases (small API cost)
```
Every model call, tool call and result is written to `agent.log`.

## Layout
- `agent.py` - the tool-use loop, error handling, logging
- `tools.py` - tool functions and the schemas Claude sees (mock data by default)
- `salesforce_tools.py` - Salesforce REST versions of the tools (used when `USE_SALESFORCE=1`)
- `evals.py` - eval harness: 12 checks across 4 cases, prints pass/fail and cost
- `data/mock_data.json` - sample accounts, articles and cases
- `rag.py` - vector search over the knowledge base (Chroma)
- `retrieval_evals.py` - compares keyword and vector search (no API calls)
- `new_case.py` - creates a case in the Salesforce Developer org
- `data/knowledge_base.json` - 14 fake support articles for retrieval
- `mcp_server.py` - MCP server exposing the agent's tools
- `mcp_client_test.py` - small client that lists and calls the server's tools
- `mcp_evals.py` - evals for the MCP server (no API calls)
- `judge.py` - LLM judge that fact-checks agent summaries against tool results
- `trace_report.py` - reads run traces: cost, latency and tool errors (no API calls)
- `new_case.py` — create a test case in the Developer org (optional --parent)

## Example runs

Terminal output of agent runs: each tool call, the final triage summary and the token cost.

<img width="1121" height="661" alt="image" src="https://github.com/user-attachments/assets/3f096f64-ea1b-4952-b955-8a230b221b40" />

<img width="1117" height="666" alt="image" src="https://github.com/user-attachments/assets/4ea5f0b1-1fd3-4ddc-993e-145eec7cc4c0" />

<img width="1110" height="751" alt="image" src="https://github.com/user-attachments/assets/6c8f6f87-6da5-4e72-aa21-774ffaefa9fd" />

## What I learned
- Claude decides which tools to call; my code runs them and returns the results in a loop with a step limit.
- Tool failures are returned to the model as errors, not raised, so the agent can recover (see the C-1003 run).
- Logging every step makes the agent's decisions easy to debug.

## Tracing and evals

Every run appends structured events to `traces/traces.jsonl` (model calls, tool calls, cost, latency). `python trace_report.py` summarises them.

`evals.py` has rule-based checks plus model-graded checks: a second Claude call fact-checks each summary against what the tools actually returned. The judge is itself tested on a true and a false summary. The judge is a model, so it can be wrong or inconsistent; one check flipped between two runs of identical code.

## Linked follow-up cases

When no knowledge article fixes a problem, the agent can create one follow-up case with
`create_case`. It passes `parent_case` (the case being triaged), and in Salesforce the new
case gets a real `ParentId`. If the parent doesn't exist, the tool refuses and creates nothing.
A limit of one new case per run is enforced in code.

Found by the model-graded eval: an earlier version said the new case was "linked" when no link
existed. The link is now real, and an eval checks it.

The full eval suite runs in mock mode (no writes to Salesforce). The Salesforce link was
verified by hand in a Developer Edition org with fake data.

The judge also caught the agent claiming who would do a task, though tasks have no assignee; the prompt now forbids that.

## Limitations
- Knowledge search is simple keyword matching (RAG is next)
- Small eval set; keyword checks can be flaky

## Next steps
- RAG with a vector database
- An MCP server exposing the tools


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

## MCP server

`mcp_server.py` exposes three of the agent's tools (`lookup_account`, `search_knowledge`, `create_task`) over the Model Context Protocol, so any MCP client can call them. `create_case` is deliberately not exposed.

Register it with Claude Code (use your own paths):

    claude mcp add case-triage -- <path-to-venv>\Scripts\python.exe <path-to-project>\mcp_server.py

`python mcp_evals.py` checks that the server exposes exactly the intended tools and that results over MCP match direct calls (no API calls).

Tested with Claude Code and the Claude desktop app, in mock mode, with fake data.