# ForgeServe

> A production-oriented inference gateway for serving self-hosted language models with authentication, streaming, admission control, persistence and observability.

[![CI](https://github.com/KebingZ/ForgeServe-Ollama-gateway/actions/workflows/ci.yml/badge.svg)](https://github.com/KebingZ/ForgeServe-Ollama-gateway/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688)
![Ollama](https://img.shields.io/badge/Ollama-Qwen3%201.7B-black)
![License](https://img.shields.io/badge/License-MIT-green)

![ForgeServe overview](docs/assets/hero.png)

## Demo & Screenshots

| Chat console | OpenAPI documentation |
|---|---|
| ![Chat console](docs/assets/chat-ui.gif) | ![OpenAPI](docs/assets/api-docs.gif) |

| Dependency readiness | Grafana observability |
|---|---|
| ![Readiness](docs/assets/health-ready.png) | ![Grafana](docs/assets/grafana-dashboard.png) |

## What this demonstrates

- Real local-model inference through Ollama—not a mocked AI response
- OpenAI-style streaming and non-streaming chat APIs
- API-key authentication and scoped permissions
- Redis token-bucket rate limiting
- Bounded concurrency, queue timeout and backpressure
- Per-model circuit breakers and readiness checks
- PostgreSQL conversation persistence
- Prometheus metrics, Grafana dashboards and structured logs
- Automated unit, integration and reliability tests


# ForgeServe

ForgeServe is a production-oriented gateway for serving self-hosted language models. It
demonstrates the systems around an LLM rather than hiding them behind a third-party AI API:
streaming, authentication, admission control, failure recovery, persistence, telemetry, and
repeatable load testing.

The gateway has first-class clients for native Ollama and OpenAI-compatible vLLM servers. A
deterministic mock remains available for automated tests, but the included laptop configuration
uses a real Ollama model.

## Engineering highlights

- OpenAI-style chat completion endpoint with JSON and Server-Sent Events modes
- Per-key token-bucket rate limiting in Redis
- Bounded inference concurrency, finite queue, queue timeout, and cancellation
- Per-model circuit breakers and health-checked model activation
- Hashed API keys with scoped permissions
- PostgreSQL conversations, messages, request timings, and evaluation feedback
- Request IDs, structured logs, Prometheus metrics, Grafana dashboard, and optional OTLP traces
- Alembic migrations, Docker Compose, unit/integration/reliability tests, and Locust workloads

## Architecture

```mermaid
flowchart TD
    Client[Web or API client] --> API[FastAPI gateway]
    API --> Guard[Auth, rate limit, queue]
    Guard --> Model[Ollama or self-hosted vLLM]
    API --> Data[PostgreSQL and Redis]
    API --> Obs[Logs, metrics, traces]
```

The application is a modular monolith. Model inference remains a separate process because it has
an independent resource profile, failure mode, and deployment lifecycle. See
[`docs/architecture.md`](docs/architecture.md) for the request sequence and boundaries.

## Quick start with a real local model

Requirements: Docker Desktop or Docker Engine with Compose, plus Ollama installed on the host.

Install the recommended laptop model before starting ForgeServe:

```bash
ollama pull qwen3:1.7b
ollama run qwen3:1.7b "Reply with exactly: model ready"
```

On Windows PowerShell:

```powershell
Copy-Item .env.ollama.example .env
docker compose up --build -d postgres redis
docker compose run --rm api alembic upgrade head
docker compose run --rm api python scripts/seed_database.py
docker compose up --build -d postgres redis api frontend
```

The seed command prints a new API key once. Store it immediately; only its SHA-256 digest is
persisted.

Open:

- Chat console: <http://localhost:8080>
- OpenAPI: <http://localhost:8000/docs>
- Prometheus: <http://localhost:9090> (optional monitoring profile)
- Grafana: <http://localhost:3000> (optional monitoring profile)

Start the optional monitoring stack on a machine with enough memory:

```bash
docker compose --profile monitoring up -d
```

Health checks:

```bash
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
```

## Local Python development

Python 3.12 is required.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
cp .env.example .env
docker compose up -d postgres redis
alembic upgrade head
python scripts/seed_database.py
uvicorn forgeserve.main:app --reload
```

When running Python outside Docker, change the database and Redis hosts in `.env` from
`postgres`/`redis` to `localhost`.

## Chat API

Non-streaming request:

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $FORGESERVE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "stream": false,
    "messages": [{"role": "user", "content": "Explain backpressure."}]
  }'
```

Streaming request:

```bash
curl -N http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $FORGESERVE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "stream": true,
    "messages": [{"role": "user", "content": "Explain backpressure."}]
  }'
```

The stream produces `token`, `usage`, `completed`, or `error` events. The server also emits SSE
comments as keepalives while a model is temporarily silent.

## Real Ollama backend

The included `.env.ollama.example` selects `qwen3:1.7b` and reaches the Ollama process on the
host through `host.docker.internal`:

```dotenv
ACTIVE_MODEL_ID=qwen3:1.7b
MODEL_ENDPOINTS_JSON=[{"id":"qwen3:1.7b","backend":"ollama","base_url":"http://host.docker.internal:11434","timeout_seconds":240,"keep_alive":"10m","think":false}]
```

The Ollama client uses the native `/api/chat` streaming protocol. Its health check calls
`/api/tags` and only reports healthy when the configured model is actually installed. JSON
responses use Ollama's prompt and completion counts; streaming usage remains estimated by the
gateway because token totals arrive at the end of Ollama's stream. The laptop profile explicitly
sets `think=false` because Qwen3 thinking is enabled by default in Ollama and consumes extra time
and memory; change it to `true` on stronger hardware when reasoning traces are desired.

Verify host access from the API container:

```bash
docker compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/tags').status)"
```

See [`docs/windows-ollama.md`](docs/windows-ollama.md) for external-drive storage, Windows
commands, troubleshooting, and model fallback instructions.

## Real vLLM backend

Start an OpenAI-compatible vLLM server separately, then configure:

```dotenv
ACTIVE_MODEL_ID=Qwen/Qwen2.5-1.5B-Instruct
MODEL_ENDPOINTS_JSON=[{"id":"Qwen/Qwen2.5-1.5B-Instruct","backend":"vllm","base_url":"http://host.docker.internal:8001","timeout_seconds":60}]
```

ForgeServe deliberately does not download model weights during API startup. Ollama or vLLM owns
model allocation and lifecycle; the gateway owns authentication, admission control, persistence,
streaming, observability, and failure behaviour. The mock backend is reserved for tests and
deliberate offline development.

## Reliability behaviour

| Failure | Observable behaviour |
| --- | --- |
| Invalid/revoked API key | `401` problem response |
| Per-key budget exhausted | `429` with `Retry-After` |
| Redis unavailable | `503`, or conservative in-memory fallback when explicitly configured |
| Inference queue full | immediate `503` |
| Queue wait exceeds limit | bounded `503` rather than indefinite waiting |
| Model repeatedly fails | circuit opens and requests fail quickly |
| Model times out | `504` for JSON; typed `error` event for a stream already started |
| Client disconnects | async generator closes and scheduler capacity is released |
| Dependency not ready | `/health/ready` returns `503` with per-component detail |

The complete analysis is in [`docs/failure-modes.md`](docs/failure-modes.md).

## Test and load-test commands

```bash
pytest
ruff check src tests
ruff format --check src tests
mypy src
```

Run Locust after creating an API key:

```bash
export FORGESERVE_API_KEY=fs_live_...
./scripts/run_load_test.sh
```

Do not publish invented benchmark numbers. Record hardware, model precision, context length,
concurrency, test duration, and the exact commit in `docs/load-test-report.md`.

## Repository map

```text
src/forgeserve/
├── api/              HTTP boundary, SSE encoding, error mapping
├── auth/             API-key generation, lookup, permissions
├── conversations/    Conversation repository and service
├── database/         SQLAlchemy models and session lifecycle
├── feedback/         Evaluation-signal persistence
├── inference/        Model clients, scheduler, circuit breaker, chat orchestration
├── middleware/       Request context
├── observability/    Logging, metrics, tracing, readiness
├── rate_limit/       Redis and in-memory token buckets
├── schemas/          Pydantic contracts
├── config.py         Validated environment configuration
├── errors.py         Transport-independent service errors
└── main.py           Composition root
```

## Deliberate limitations

- The scheduler is process-local. A multi-replica deployment requires shared admission control or
  per-replica routing with explicit capacity allocation.
- Model activation changes gateway routing; it does not load GPU weights itself.
- Token counts for streamed responses are estimates unless the model backend supplies usage events.
- The sample Grafana credentials and database password are development-only.
- The frontend is a reference operational console; it now creates persisted conversations and
  sends multi-turn context, but the primary product surface remains the versioned HTTP API.

These limitations are documented rather than hidden because production reliability starts with
knowing where the guarantees end.
