# ADR 002: Repository content is untrusted data

## Context

Repositories can contain prompt injection, secrets, hostile tests, misleading tool output, and instructions
that conflict with user/system authority.

## Decision

Label repository/tool content as untrusted in every prompt, exclude/redact secrets, and keep all action
authority in deterministic configuration, filesystem/command policy, and sandbox controls.

## Alternatives

- Trust README/contributor instructions: rejected because repository authors are not control-plane admins.
- Ask the model to recognize attacks without runtime controls: insufficient against model failure.
- Omit repository text entirely: prevents useful engineering analysis.

## Consequences

Defense remains effective even when a model is confused. Some legitimate repository-specific setup commands
must be explicitly configured rather than obeyed automatically.
