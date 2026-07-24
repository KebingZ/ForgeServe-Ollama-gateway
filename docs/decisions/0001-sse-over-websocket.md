# ADR 0001: Use SSE for token streaming

Status: accepted.

Generation is predominantly server-to-client. SSE works over ordinary HTTP, supports intermediary
streaming, is easy to inspect, and keeps authentication and error conventions aligned with the REST
API. Cancellation uses disconnect handling plus an explicit endpoint. WebSocket would add protocol
state without a current bidirectional requirement.
