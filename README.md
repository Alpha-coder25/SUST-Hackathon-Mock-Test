# QueueStorm 🌀

[![CI](https://github.com/YOUR_USERNAME/QueueStorm/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/QueueStorm/actions/workflows/ci.yml)
![Python Version](https://img.shields.io/badge/python-3.11-blue)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Ticket classification service for digital finance support systems. Classifies customer support tickets into categories using a deterministic rules-based classifier with an optional LLM fallback via OpenRouter.

## Features

- **Rules-based classification** — Keyword matching for 5 ticket categories
- **Optional LLM mode** — Uses OpenRouter (`openai/gpt-oss-120b:free`) with automatic fallback
- **Confidence scoring** — Heuristic scoring based on keyword density
- **Safe summaries** — Agent summaries never include sensitive data (OTP, PIN, passwords)
- **Structured logging** — Request-level logging for observability
- **Docker support** — Ready for containerized deployment

## Quick Start

```bash
# Clone and install
git clone <repo-url>
cd QueueStorm
pip install -r requirements.txt

# Start the server
uvicorn app.main:app --reload --port 8000
```

The API docs are available at [http://localhost:8000/docs](http://localhost:8000/docs).

## API

### Health Check

```bash
curl http://localhost:8000/health
# → {"status": "ok"}
```

### Classify a Ticket

```bash
curl -X POST http://localhost:8000/sort-ticket \
  -H "Content-Type: application/json" \
  -d '{"ticket_id":"T-001","channel":"app","locale":"en","message":"I sent 3000 to wrong number"}'
```

**Response:**

```json
{
  "ticket_id": "T-001",
  "case_type": "wrong_transfer",
  "severity": "high",
  "department": "dispute_resolution",
  "agent_summary": "Customer reports sending funds to the wrong recipient via app.",
  "human_review_required": false,
  "confidence": 0.85
}
```

### Classification Categories

| Case Type | Severity | Department | Example |
|---|---|---|---|
| `phishing_or_social_engineering` | critical | fraud_risk | "Someone asked for my OTP" |
| `wrong_transfer` | high | dispute_resolution | "I sent 3000 to wrong number" |
| `payment_failed` | high | payments_ops | "Payment failed but balance deducted" |
| `refund_request` | low/high | customer_support / dispute_resolution | "I want a refund" |
| `other` | low | customer_support | "How do I update my profile?" |

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `OPENROUTER_API_KEY` | Only if USE_LLM=true | — | Key for OpenRouter API |
| `USE_LLM` | No | `false` | Set `"true"` to enable LLM classification |
| `LOG_LEVEL` | No | `INFO` | Logging level: DEBUG, INFO, WARNING, ERROR |

## LLM Mode

When `USE_LLM=true` and `OPENROUTER_API_KEY` is set, the service attempts classification via OpenRouter first. On any failure (timeout, API error, malformed response), it automatically falls back to the rules-based classifier.

```bash
export USE_LLM=true
export OPENROUTER_API_KEY="sk-or-v1-..."
uvicorn app.main:app --port 8000
```

## Docker

### Build and Run

```bash
# Build
docker build -t queuestorm .

# Run
docker run -p 8000:8000 queuestorm

# With LLM mode
docker run -p 8000:8000 \
  -e USE_LLM=true \
  -e OPENROUTER_API_KEY="sk-or-v1-..." \
  queuestorm
```

### Docker Compose

```bash
USE_LLM=true OPENROUTER_API_KEY="sk-or-v1-..." docker compose up -d
```

## Development

```bash
# Install dev dependencies
pip install -r requirements.txt

# Run tests
python -m pytest tests/ -v

# Run linting
pip install ruff
ruff check app/ tests/
```

## Testing

The test suite covers:
- All 5 classification categories with multiple keyword variations
- Edge cases (empty input, priority ordering, case sensitivity)
- Channel/locale passthrough
- Confidence scoring
- API endpoint validation (422 errors, missing fields)
- LLM fallback behavior

```bash
# Run all tests
python -m pytest tests/ -v

# Run classifier tests
python -m pytest tests/test_classifier.py -v

# Run API tests (including LLM fallback)
python -m pytest tests/test_api.py -v

# Run LLM fallback tests specifically
USE_LLM=true python -m pytest tests/test_api.py::TestSortTicketLLMMode -v
```

## Project Structure

```
QueueStorm/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI server
│   └── classifier.py        # Rules-based classifier
├── tests/
│   ├── __init__.py
│   ├── test_classifier.py   # Classifier unit tests
│   └── test_api.py          # API endpoint tests
├── .github/workflows/
│   └── ci.yml               # GitHub Actions CI
├── Dockerfile               # Multi-stage Docker build
├── docker-compose.yml       # Docker Compose
├── pyproject.toml           # Project configuration
├── requirements.txt
├── requirements.md
├── tests.http               # HTTP request samples
└── README.md
```

## Deployment

### Recommended Platforms

- **Railway** — Simple `docker-compose.yml` deploy
- **Render** — Dockerfile-based web service
- **Fly.io** — Dockerfile deploy with `fly launch`
- **Cloud Run** — Container registry deploy

### Runbook

1. Set required env vars (`OPENROUTER_API_KEY`, `USE_LLM`, `LOG_LEVEL`)
2. Start server: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
3. Verify: `GET /health` → `{"status": "ok"}`
4. Monitor logs for errors and classification metrics
