# Operations runbook

Each procedure follows symptoms → diagnostics → likely cause → recovery → verification. Preserve sanitized
run IDs and artifacts; never paste provider keys or entire proprietary files into tickets.

## Agent stuck in a repair loop

**Symptoms:** repeated `DEBUGGING → EDITING → TESTING`, high repair counter, no terminal status.

**Diagnostics:** inspect `GET /runs/{id}/steps`, `repair_attempts_total`, configured
`max_repair_attempts`, and the latest recorded test exit. Confirm time is advancing and cancellation state.

**Likely cause:** repair budget misconfiguration, worker running an older build, or a test command that does
not terminate.

**Recovery:** request cancellation. If it is not observed before the command timeout, terminate the isolated
container/workspace process. Never increase retries until the repeated diagnosis is understood.

**Verification:** run becomes `CANCELLED` or `FAILED`; no process remains; source Git status is unchanged;
the next fixture run stops at the configured retry count.

## LLM provider unavailable

**Symptoms:** `ProviderUnavailable`, 401/403, rate-limit, timeout, or malformed structured output.

**Diagnostics:** inspect model-call status/latency without prompts, provider health, secret injection, selected
stage route, model access, and account limits.

**Likely cause:** missing/expired key, unavailable model, wrong local base URL, rate limit, or incompatible
structured-output support.

**Recovery:** rotate/inject the key, choose an accessible configured model/provider, or wait for the provider.
Do not log/test the full key. Resume as a new run; incomplete workspaces are disposable.

**Verification:** a small dry run returns validated schemas and records provider/model/request metadata.

## Sandbox fails to start

**Symptoms:** `/ready` 503, `SandboxUnavailable`, Docker daemon error, Seatbelt operation-not-permitted.

**Diagnostics:** run `docker info`, confirm `ai-engineer-sandbox:1.0.0`, inspect worker permissions, and verify
the platform is Docker or macOS. Nested Seatbelt may be denied by an outer corporate sandbox.

**Likely cause:** missing daemon/image, unauthorized socket, nested sandbox restriction, or unsupported OS.

**Recovery:** build/start Docker or move the run to a configured worker. Never bypass by enabling unrestricted
host subprocess execution or mounting the Docker socket in the API container.

**Verification:** `/ready` reports a backend; sandbox tests prove network denial and timeout; the fixture runs.

## Test command hangs

**Symptoms:** no test output, command duration reaches timeout, run fails with `SandboxTimeout`.

**Diagnostics:** inspect the exact command/timeout and sandbox container process. Determine whether the test
waits on network, UI, stdin, a lock, or an infinite loop.

**Likely cause:** hostile/buggy test, external service expectation, deadlock, or too-small legitimate timeout.

**Recovery:** allow the timeout to kill the sandbox. Fix the test or provide an isolated dependency fixture.
Raise timeout only with evidence. Do not enable network broadly.

**Verification:** the targeted command terminates twice within budget; no orphan process/container remains.

## High model cost or token use

**Symptoms:** token metric surge, model-call budget exhausted, unusual per-run latency/cost.

**Diagnostics:** compare context token count, file ranking, calls by stage, malformed-output retries, and repair
count. Look for giant relevant files or task terms matching generated content.

**Likely cause:** permissive context budget, poor task specificity, repeated invalid schemas, or repair churn.

**Recovery:** reduce token/model/repair budgets, tighten exclusions/ranking, fix schema compatibility, route
simple stages to a lower-cost model after evaluation, and cancel outliers.

**Verification:** rerun representative tasks and compare success first, then calls/tokens/latency/cost.

## Database unavailable

**Symptoms:** `/ready` 503, `PersistenceError`, missing status updates, SQLite locked/disk-full errors.

**Diagnostics:** check volume space/permissions, database path, WAL files, process count, and filesystem health.

**Likely cause:** read-only/missing volume, disk exhaustion, corruption, or unsupported multi-host sharing.

**Recovery:** stop new runs, preserve/copy database and WAL safely, restore space/permissions or a known-good
backup, then restart one instance. Do not put SQLite on an unsafe shared network filesystem.

**Verification:** `PRAGMA integrity_check` is clean, `/ready` passes, and create/update/read of a fixture run
works.

## Malicious repository detected

**Symptoms:** prompt-injection text, path/command violation, secret finding, attempted network access, fork
storm, or critical security review.

**Diagnostics:** stop model transmission, preserve sanitized path/rule/run metadata, identify repository and
commit, inspect sandbox events, and determine whether any credential was mounted (it should not be).

**Likely cause:** intentionally hostile repository, compromised dependency/test, or poisoned generated file.

**Recovery:** cancel/quarantine the run and repository snapshot, isolate the worker, rotate any credential
whose exposure cannot be ruled out, and block the repository revision. Never run it unsandboxed to diagnose.

**Verification:** no outbound connection or external file write occurred, source is unchanged, credentials
are valid/rotated, and the malicious regression test remains blocked.

## Patch fails to apply

**Symptoms:** `PatchError`, corrupt hunk, path rejection, whitespace error, or `git apply --check` failure.

**Diagnostics:** inspect `patch.diff`, current workspace diff, proposed file paths, hunk counts, and whether a
prior repair changed the same lines.

**Likely cause:** malformed model diff, stale context, overlapping repair, rename/binary edit, or traversal.

**Recovery:** do not use `--reject` or force. Re-index current workspace and request a fresh minimal diff; if
the repair budget is spent, fail the run for human review.

**Verification:** `git apply --check` passes in a new isolated baseline, only planned files change, and tests
execute from the cleanly applied patch.
