# Sandbox security

## Required invariants

- Autonomous execution never uses the supplied repository as its working directory.
- The command has no shell interpreter and must match an allowlist before process creation.
- Only the isolated workspace is writable.
- Network is denied by the execution boundary.
- Host roots, SSH/cloud credentials, environment files, and the Docker socket are not mounted.
- CPU/wall time/output are bounded everywhere; Docker additionally enforces memory and PID limits.

## Docker backend

The production backend invokes one short-lived container per command with:

```text
--rm --network=none --read-only
--cap-drop=ALL --security-opt=no-new-privileges
--cpus=1 --memory=768m --pids-limit=128
--tmpfs=/tmp:rw,noexec,nosuid,size=128m
--user=<calling non-root uid>:<gid>
--mount=type=bind,src=<unique-workspace>,dst=/workspace,rw
```

The image itself declares an unprivileged user. Matching the invoking UID lets a non-root container write a
rootless temporary worktree on Linux. There is no privileged mode, host network, host root, `$HOME`, SSH,
cloud configuration, or Docker socket mount.

The sandbox image includes only Python, pytest, Ruff, and mypy. Project dependencies must be baked into an
approved image or supplied from a controlled offline cache. The agent cannot download arbitrary dependencies
because network access and `curl`/`wget` are denied.

## macOS Seatbelt backend

The developer backend uses `sandbox-exec` with default deny, no network, workspace/temp-only writes, a
home-directory read denial, and explicit read exceptions for the active virtual environment and workspace.
`/etc`, `/private/etc`, host temporary data, and `/private/var/run` are denied; only parent-path metadata
needed by the test collector is exposed. `/dev/null` is the only writable device.

Darwin rejects usable per-process address-space limits and defines `RLIMIT_NPROC` per login user rather than
per sandbox. Seatbelt therefore enforces filesystem/network, the command policy prevents a general shell,
and code enforces CPU and wall-clock deadlines. Docker remains the production choice for hard memory/PID
isolation. Tests verify host-file and network denial plus forced termination of a hanging test.

## Workspace lifecycle

Clean Git sources use `git worktree add --detach <temp> HEAD`. Dirty repositories use an isolated copy so
uncommitted user work is represented without changing it. Copies exclude `.git`, environment files,
dependency/build/cache trees, and runtime artifacts before creating a local baseline commit.

On completion or failure, cleanup validates the generated temporary directory prefix and removes only that
workspace. A final patch artifact is enough to accept changes later with `ai-engineer apply <run-id>`.

## Defense in depth

Filesystem guards still operate even inside a sandbox. Diff paths are parsed and validated before `git
apply --check`. Tool results are bounded. Secret scanning occurs before model transmission and again over
the final additions. The design assumes hostile tests and treats a sandbox escape as a critical incident.
