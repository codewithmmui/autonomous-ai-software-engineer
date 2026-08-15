# ADR 005: Bound every repair loop

## Context

Autonomous debugging can oscillate, repeatedly modify the same lines, consume unlimited model budget, and
leave the operator without a clear terminal result.

## Decision

Default to at most three repair attempts and also enforce model-call, step, context, execution, wall-clock,
and concurrency budgets. Persist each attempt and actual failure before retrying.

## Alternatives

- Retry until tests pass: unsafe, costly, and can never terminate.
- No repair: discards a major advantage of agentic execution.
- Time limit only: does not provide predictable calls/cost or attempt evidence.

## Consequences

Runs terminate predictably and operators can compare attempts. Some solvable tasks stop early; users can
raise limits explicitly after reviewing evidence.
