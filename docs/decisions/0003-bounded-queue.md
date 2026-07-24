# ADR 0003: Bound the inference queue

Status: accepted.

An unlimited queue converts overload into unbounded latency and memory growth. ForgeServe caps both
queue length and wait time. Excess work receives a typed `503` so clients can apply backoff and the
service remains predictable.
