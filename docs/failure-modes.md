# Failure modes

| Component or event | Detection | Behaviour | Recovery |
| --- | --- | --- | --- |
| Invalid API key | hash lookup fails | `401`, no model work | create or enable a key |
| Redis unavailable | Redis command raises | fail closed by default; optional local conservative fallback | readiness remains unhealthy until Redis recovers |
| Queue full | scheduler sees configured bound | immediate `503` and `Retry-After` | client retries with backoff |
| Queue timeout | semaphore wait reaches deadline | `503`, queued task removed | capacity release or scale model serving |
| Model timeout | HTTP or application timeout | `504` before headers, SSE error after stream starts | breaker records failure; client may retry |
| Repeated model errors | breaker threshold reached | fast `503` while circuit is open | one half-open probe after recovery window |
| Client disconnect | ASGI disconnect / generator close | pending model iteration cancelled and slot released | none required |
| PostgreSQL unavailable | SQLAlchemy operation fails | request fails; readiness becomes unhealthy | restore database connectivity |
| Application shutdown | ASGI lifespan exits | resources close after in-flight handling by the server | orchestrator starts replacement |

## Important streaming constraint

After an SSE response has started, HTTP status is already `200`. A later model failure must therefore
be represented as an `event: error` frame, not a new HTTP 5xx status. Non-streaming requests can use a
normal problem response.

## Retry policy

ForgeServe does not automatically restart a generation after the first token has been delivered;
doing so could duplicate content. Safe retries are limited to failures before output is observable,
and clients should use request IDs and application-level idempotency before broader retry automation
is added.
