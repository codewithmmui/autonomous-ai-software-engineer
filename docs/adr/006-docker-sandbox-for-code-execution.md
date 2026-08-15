# ADR 006: Docker sandbox for production code execution

## Context

Generated code and repository tests can be malicious. A temporary directory alone cannot prevent reading
host credentials, networking, forking, or exploiting excessive resources.

## Decision

Use one hardened, non-root, no-network Docker container per command as the production boundary. Do not mount
the Docker socket or host credentials. Offer a documented Seatbelt backend for macOS development.

## Alternatives

- Host subprocess plus cwd: rejected because it is not an isolation boundary.
- Long-lived shared container: cross-run contamination and weak cleanup.
- MicroVMs: stronger isolation but exceeds the local-first operational footprint for v1.

## Consequences

Runs require an available sandbox image/daemon and prebuilt dependencies. Containers still share a kernel;
high-assurance deployments should migrate the backend seam to disposable VMs or microVMs.
