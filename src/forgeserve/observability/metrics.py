from __future__ import annotations

import time

from prometheus_client import Counter, Gauge, Histogram, generate_latest
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HTTP_REQUESTS = Counter(
    "forgeserve_http_requests_total",
    "HTTP requests handled by the API",
    ["method", "path", "status"],
)
HTTP_DURATION = Histogram(
    "forgeserve_http_request_duration_seconds",
    "End-to-end HTTP request duration",
    ["method", "path"],
)
INFERENCE_REQUESTS = Counter(
    "forgeserve_inference_requests_total",
    "Inference requests by outcome",
    ["model", "outcome"],
)
INFERENCE_DURATION = Histogram(
    "forgeserve_inference_duration_seconds",
    "Model inference duration",
    ["model"],
)
QUEUE_DURATION = Histogram(
    "forgeserve_inference_queue_duration_seconds",
    "Time spent waiting for inference capacity",
    ["model"],
)
TIME_TO_FIRST_TOKEN = Histogram(
    "forgeserve_time_to_first_token_seconds",
    "Time from admission to the first streamed token",
    ["model"],
)
GENERATED_TOKENS = Counter(
    "forgeserve_generated_tokens_total",
    "Approximate generated tokens",
    ["model"],
)
ACTIVE_INFERENCE = Gauge(
    "forgeserve_active_inference_requests",
    "Inference requests currently holding capacity",
)


class InferenceMetrics:
    def observe_queue(self, model: str, seconds: float) -> None:
        QUEUE_DURATION.labels(model=model).observe(seconds)

    def started(self) -> None:
        ACTIVE_INFERENCE.inc()

    def finished(self, *, model: str, outcome: str, duration: float, tokens: int = 0) -> None:
        ACTIVE_INFERENCE.dec()
        INFERENCE_REQUESTS.labels(model=model, outcome=outcome).inc()
        INFERENCE_DURATION.labels(model=model).observe(duration)
        if tokens:
            GENERATED_TOKENS.labels(model=model).inc(tokens)

    def first_token(self, model: str, seconds: float) -> None:
        TIME_TO_FIRST_TOKEN.labels(model=model).observe(seconds)


class MetricsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        method = scope.get("method", "UNKNOWN")
        route = scope.get("route")
        path = getattr(route, "path", scope.get("path", "unknown"))
        status_code = 500
        started = time.monotonic()

        async def observe_send(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, observe_send)
        finally:
            HTTP_REQUESTS.labels(method=method, path=path, status=str(status_code)).inc()
            HTTP_DURATION.labels(method=method, path=path).observe(time.monotonic() - started)


def metrics_payload() -> bytes:
    return generate_latest()
