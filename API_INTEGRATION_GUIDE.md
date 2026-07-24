# ForgeServe API integration guide

The API contracts initially delivered in isolation are now connected to concrete implementations
throughout the project.

| API contract | Concrete implementation |
| --- | --- |
| `AuthenticationService` | `auth/service.py::APIKeyAuthenticationService` |
| `RateLimiter` | `rate_limit/redis_limiter.py::RedisRateLimiter` |
| `ChatService` | `inference/chat_service.py::ChatService` |
| `ConversationService` | `conversations/service.py::ConversationService` |
| `FeedbackService` | `feedback/service.py::FeedbackService` |
| `HealthService` | `observability/health.py::HealthService` |
| `ModelService` | `inference/model_registry.py::ModelRegistry` |

`main.py` is the composition root. During the FastAPI lifespan it creates PostgreSQL, Redis,
model clients, repositories, and services, stores an immutable `ApiContainer` on application state,
and closes long-lived resources during shutdown.

## Request flow

1. `RequestContextMiddleware` validates or creates a request ID.
2. FastAPI validates the Pydantic input schema.
3. `get_current_principal` hashes and authenticates the Bearer API key.
4. Chat requests pass through the Redis token bucket.
5. The route invokes a service through `ApiContainer`.
6. Service errors are mapped to a stable problem response.
7. Streams are encoded as SSE and close their generator on disconnect.

## Extension rule

New routes should depend on a small Protocol in `api/dependencies.py`; their implementation should
live outside `api`. Database sessions, Redis clients, and model clients must be created in the
composition root rather than inside route functions.
