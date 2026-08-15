# Evaluation

## Objective authority

The evaluator intentionally is not an LLM-only judge. It computes a score but applies objective hard gates
after tests and security review.

| Signal | Default weight | Evidence |
|---|---:|---|
| Executed tests | 0.35 | Non-empty command results and zero exits |
| Static analysis | 0.15 | Applicable analyzer exits; neutral when not applicable |
| Security | 0.20 | Deterministic findings and severity |
| Independent review | 0.20 | Validated reviewer rubric |
| Minimality | 0.10 | Parsed files/additions/deletions |

`READY_FOR_REVIEW` requires a non-empty text patch, at least one passing test command, passing applicable
static analysis, no blocking security finding, reviewer approval, and score at or above 0.78. Reviewer praise
cannot override a failed test or critical finding.

## Patch rubric

The independent reviewer scores correctness, minimality, test quality, security, maintainability, and
acceptance-criteria coverage from 0–10 and returns explicit findings. The deterministic scorer averages these
fields and caps their influence at 20%.

## Benchmarking

Evaluation task definitions include a buggy snapshot, task file, visible test command, and expected behavior.
`scripts/benchmark.py` records success, repair attempts, model calls, elapsed time, and actual test status.
It prints `NOT RUN` when provider credentials are absent. Public tasks are small by design; private hidden
tests can be mounted by a benchmark runner without teaching expected patches to the model.

## Reproducibility

The deterministic demo provider is limited to the bundled fixture and reports zero model tokens/cost. It
validates platform mechanics, not model quality. Production model benchmarks must name the model snapshot,
provider, prompt/config revision, sandbox image digest, task revision, and date.
