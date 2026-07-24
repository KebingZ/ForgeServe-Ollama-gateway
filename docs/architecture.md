# Architecture

## Boundaries

ForgeServe keeps HTTP, application policy, persistence, and model transport separate:

1. `api` validates transport input, authenticates callers, and formats HTTP/SSE output.
2. `inference.ChatService` owns request lifecycle and model-facing business rules.
3. repositories own SQL statements and transactions.
4. `InferenceClient` isolates the model protocol from the rest of the application.
5. the composition root in `main.py` creates long-lived resources once and closes them once.

## Streaming request sequence

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant S as Scheduler
    participant M as Model
    participant D as Database
    C->>A: POST chat completion
    A->>A: Authenticate and rate limit
    A->>D: Store queued request
    A->>S: Request bounded slot
    S-->>A: Slot and queue time
    A->>M: Start model stream
    loop Each token
        M-->>A: Token
        A-->>C: SSE token event
    end
    A->>D: Store outcome and timings
    A-->>C: Usage and completed events
```

## Persistence

PostgreSQL is authoritative for users, key metadata, conversations, model requests, and feedback.
Redis stores short-lived rate-limit state. A Redis loss therefore affects request admission but does
not lose user content.

## Model ownership

The model server owns weights, GPU memory, and batching. ForgeServe owns authentication, public
request semantics, durable records, overload behaviour, and observability. This separation allows a
mock tests, a real local Ollama model, and a GPU-backed vLLM server to use the same external API.

## Scaling boundary

The first deployment is one API replica with a process-local scheduler. Before horizontal scaling,
capacity allocation must become explicit: either each API replica owns a known model replica, or
admission state moves to a shared coordinator. Blindly adding API replicas would bypass the global
concurrency limit.
