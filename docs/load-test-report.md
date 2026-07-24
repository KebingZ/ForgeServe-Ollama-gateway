# Load-test report

This file is intentionally a reproducible report template. Replace every `TBD` only with measured
results.

## Environment

| Field | Value |
| --- | --- |
| Commit | TBD |
| Date | TBD |
| Model and precision | TBD |
| Model server version | TBD |
| GPU / CPU / RAM | TBD |
| Context and maximum output | TBD |
| API concurrency / queue settings | TBD |
| Locust users and spawn rate | TBD |
| Test duration | TBD |

## Results

| Metric | Result |
| --- | ---: |
| Successful requests | TBD |
| Expected `429` responses | TBD |
| Expected `503` responses | TBD |
| Unexpected 5xx | TBD |
| p50 time to first token | TBD |
| p95 time to first token | TBD |
| p95 total duration | TBD |
| Generated tokens / second | TBD |
| Peak API memory | TBD |

## Interpretation

- Where did p95 latency begin to rise?
- Did the bounded queue preserve API stability during bursts?
- Were overload responses predictable rather than timeouts?
- Did memory return to baseline after disconnected clients?
- What is the next limiting resource?
