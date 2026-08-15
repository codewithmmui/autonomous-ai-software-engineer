# Agent loop

## Sequence

```mermaid
sequenceDiagram
    participant U as User/API
    participant O as Orchestrator
    participant R as Repository intelligence
    participant M as Model stages
    participant S as Sandbox
    participant E as Evaluator

    U->>O: TaskSpec
    O->>O: Create isolated workspace
    O->>R: Summarize, index, rank, redact
    O->>M: Analyze task
    O->>M: Synthesize cited evidence
    O->>M: Produce minimal plan
    opt Capture baseline
      O->>S: Run tests before edits
      S-->>O: Real failure evidence
    end
    O->>M: Propose unified diff
    O->>O: Validate and apply diff
    O->>S: Focused then broad tests
    loop Failure and retry budget remains
      S-->>O: exit code, stdout, stderr, duration
      O->>M: Diagnose failure
      O->>M: Propose corrective diff
      O->>O: Validate and apply repair
      O->>S: Run tests again
    end
    O->>S: Static analysis
    O->>O: Deterministic security scan
    O->>M: Independent patch review
    O->>E: Objective checks plus bounded review score
    E-->>U: Patch and evidence artifacts
```

## Stopping conditions

The loop stops when tests pass, the repair count is exhausted, a security/path/command policy rejects an
operation, the model/step/context/execution budget is exhausted, a cooperative cancellation is observed, or
the wall-clock timeout expires. A failed test after the final repair is evidence, not a reason to loop again.

## Model-call discipline

Repository context is selected before each relevant call. The full repository is never serialized into a
prompt. The debugger gets the failed command and bounded output, current diff, evidence, and repair number.
The reviewer gets the final diff and recorded checks. Structured validation failure consumes a model-call
attempt and is retried only up to the configured provider retry count.

## Dry run

Dry run performs ingestion, analysis, exploration, planning, patch proposal, deterministic security review,
independent review, and evaluation without applying or executing proposed code. Because no post-patch tests
ran, deterministic evaluation cannot return `READY_FOR_REVIEW`; this is deliberate.
