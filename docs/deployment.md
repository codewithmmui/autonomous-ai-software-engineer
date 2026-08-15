# Deployment

## Local development

```bash
cp .env.example .env
make install
docker build -f docker/Dockerfile.sandbox -t ai-engineer-sandbox:1.0.0 .
make test
make api
```

Use SQLite and one API process locally. Point `AI_ENGINEER_REPOSITORY_ROOT` at the narrowest directory that
contains authorized repositories. Keep `.env` outside Git.

## Compose control plane

```bash
docker compose config
docker compose up --build
```

This starts API, Prometheus, and Grafana on an internal network with explicit host ports. API root is
read-only, capabilities are dropped, and state is isolated in named volumes. The Compose API intentionally
does not receive the host Docker socket. Consequently it reports sandbox unready until connected to a
separately deployed execution worker; `/health`, storage, metrics, and inspection remain available.

Do not “fix” this by mounting `/var/run/docker.sock`: that gives the API effective host root. A production
worker should expose a narrow authenticated job protocol, create one disposable sandbox per command, and
return signed/bounded execution evidence.

## Production checklist

1. Build API and sandbox images in CI; scan both and retain SBOM/provenance.
2. Pin deployed image digests and use an unprivileged runtime profile.
3. Store provider credentials in a secret manager and inject only into the control plane, never sandboxes.
4. Run workers on dedicated nodes with no cloud instance credentials and default-deny egress.
5. Place the API behind authentication/TLS and authorize repository identifiers rather than arbitrary paths.
6. Replace process-local repository locks and SQLite with distributed leases/PostgreSQL before horizontal
   scaling. This repository intentionally does not claim that adapter is implemented.
7. Send structured logs/metrics to a protected backend; alert on failure, repair, latency, token, and active
   run saturation.
8. Back up the evidence database and artifacts according to source-retention policy; never back up temp
   workspaces or provider secrets.

## Readiness

`/health` proves the process responds. `/ready` checks SQLite and an execution backend. A 503 readiness
response prevents a control plane without isolation from accepting production traffic as healthy.

## Upgrade and rollback

Run migrations before traffic when schema migrations are introduced (v1 creates tables idempotently).
Deploy by immutable image digest. Roll back the API image and sandbox image independently, preserve the
SQLite volume, and validate `/ready` plus one trusted fixture run. Generated patches are ordinary Git diffs;
they have no deployment coupling.
