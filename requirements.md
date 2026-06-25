# Requirements

## Runtime
- Python 3.10+
- FastAPI, Uvicorn, Pydantic

## Install
```bash
pip install -r requirements.txt
```

## Run locally
```bash
uvicorn app.main:app --reload --port 8000
```

## Environment Variables
| Variable | Required | Notes |
|---|---|---|
| OPENROUTER_API_KEY | Only if USE_LLM=true | Key for OpenRouter API |
| USE_LLM | No (default false) | Set "true" to enable openai/gpt-oss-120b:free, else pure rules-based |
| LOG_LEVEL | No (default INFO) | Logging level (DEBUG, INFO, WARNING, ERROR) |

## Deployment Replication / Runbook
1. Clone repo: `git clone <repo-url>`
2. Install deps: `pip install -r requirements.txt`
3. Set env vars: `OPENROUTER_API_KEY` (if using LLM mode), `USE_LLM=true|false`
4. Start server: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Verify: `GET /health` → `{"status": "ok"}`

## Endpoints
- `GET /health`
- `POST /sort-ticket`

## LLM Usage
Optional. When `USE_LLM=true`, classification is done via **OpenRouter**, model `openai/gpt-oss-120b:free`, with automatic fallback to the rules-based keyword classifier on timeout, error, or malformed response. Default is rules-based only (per brief Section 6, both are explicitly accepted).
