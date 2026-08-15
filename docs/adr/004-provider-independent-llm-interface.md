# ADR 004: Provider-independent LLM interface

## Context

Teams have different model access, privacy requirements, budgets, and local inference stacks. Vendor APIs
also encode structured output differently.

## Decision

Agents depend on a small async `LLMProvider` protocol. Provider adapters translate one internal request and
response model. A stage router selects providers/models through configuration and records usage metadata.

## Alternatives

- Import one vendor SDK throughout agents: creates lock-in and hard-to-test code.
- Lowest-common-denominator text prompts: loses reliable schema enforcement.
- Adopt a large orchestration framework: unnecessary dependency and hidden control flow for this scope.

## Consequences

Adapters are independently testable and stage routing is explicit. Feature-specific capabilities must be
added deliberately to the internal contract. Local compatible servers vary in JSON Schema compliance and may
return a typed provider error.
