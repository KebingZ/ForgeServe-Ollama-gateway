# ADR 0004: Store only API-key digests

Status: accepted.

Generated keys contain sufficient entropy for SHA-256 digest storage. The raw secret is displayed
once, and a short non-secret prefix narrows lookup candidates. This limits the impact of a database
read exposure and keeps raw credentials out of application services.
