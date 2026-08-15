# ADR 001: Use isolated Git worktrees

## Context

Autonomous edits must preserve the supplied repository, including uncommitted developer work, while still
producing an exact Git diff and supporting concurrent runs.

## Decision

Use detached temporary Git worktrees for clean repositories. Use a filtered isolated copy with a local
baseline commit for dirty or non-Git sources. Persist the final diff and remove the workspace.

## Alternatives

- Edit the source and rely on `git restore`: rejected because crashes and untracked files can destroy work.
- Full clone for every run: safe but slower and may need network/credentials.
- In-memory virtual filesystem: difficult to execute real build tools faithfully.

## Consequences

Git-native patches and cleanup are straightforward. Dirty sources cost a copy. Git worktree metadata must be
removed through Git, and distributed workers still need repository leases.
