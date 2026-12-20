# Salesforce Case Triage Agent

A small agent built with Python and the Claude API. Given a support case, Claude decides which tools to call
(look up the account, search knowledge articles, create a follow-up task), handles tool failures, and logs every step.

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

