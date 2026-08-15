# ADR 003: Deterministic checks govern final acceptance

## Context

An LLM judge can be persuasive but cannot prove that a command ran, an exit was zero, or a critical secret
was absent. Model self-review also correlates with model mistakes.

## Decision

Execute tests/static analysis, scan security, and parse patch scope before independent model review. Hard
objective gates retain final authority; the reviewer contributes only a bounded score and findings.

## Alternatives

- LLM-only approval: rejected as unverifiable.
- Deterministic checks only: misses maintainability, compatibility, and semantic concerns.
- Reviewer first: wastes model calls on objectively broken patches.

## Consequences

Reports distinguish facts from judgment. A patch can be semantically promising yet remain `NEEDS_CHANGES`
when tests fail. Some acceptance criteria still require human/product judgment.
