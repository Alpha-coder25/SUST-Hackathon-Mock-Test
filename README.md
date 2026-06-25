# QueueStorm 🌀

Ticket classification service for digital finance support systems.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Start the server
uvicorn app.main:app --reload --port 8000
```

## Usage

```bash
# Health check
curl http://localhost:8000/health

# Classify a ticket
curl -X POST http://localhost:8000/sort-ticket \
  -H "Content-Type: application/json" \
  -d '{"ticket_id":"T-001","message":"I sent 3000 to wrong number"}'
```

## API

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| `/sort-ticket` | POST | Classify a support ticket |

Interactive docs at [http://localhost:8000/docs](http://localhost:8000/docs).

## Classification

Rules-based keyword classifier covering:
- Phishing / social engineering (critical)
- Wrong transfer (high)
- Payment failed (high)
- Refund request (low/high)
- Other (low)

Optional LLM mode via OpenRouter (`openai/gpt-oss-120b:free`) with automatic fallback to rules-based.

## Sample Request

```json
{
  "ticket_id": "T-001",
  "channel": "app",
  "locale": "en",
  "message": "I sent 3000 to wrong number"
}
```

## Sample Response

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
