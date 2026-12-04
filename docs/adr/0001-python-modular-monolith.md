# ADR-0001 — Python modular monolith

Status: accepted (2026-12-04)

**Decision.** Keep one Python 3.11+ process, one asyncio loop and one container. New boundaries
are packages inside `petkit_local`, not services. No Rust rewrite and no frontend framework rewrite.

**Why.** The device-facing behaviour (exact payloads, timing, broker auth) is the hard-won part and
lives in this code. A rewrite would re-derive it without the hardware that proved it. Rust is
evaluated only in Phase 7, against benchmarks, with protocol fixtures kept as the regression suite.
