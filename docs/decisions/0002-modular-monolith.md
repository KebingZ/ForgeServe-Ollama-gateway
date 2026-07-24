# ADR 0002: Begin as a modular monolith

Status: accepted.

Authentication, conversations, feedback, and request policy share one deployment and transaction
boundary. Separating them into network services would add deployment and failure complexity without
independent scaling needs. The GPU model server remains separate because its resources and lifecycle
are materially different.
