# Architecture

## System intent

The system turns a bounded engineering task and a local repository into a reviewable patch plus evidence.
It does not grant a model direct host access, treat prose as proof, or mutate the supplied repository during
autonomous execution.

```mermaid
flowchart LR
    subgraph Control[Control plane]
      API[CLI / FastAPI] --> Engine[Run Engine]
      Engine --> State[State Machine]
      Engine --> Budget[Budget Tracker]
      Engine --> Store[(SQLite Evidence Store)]
      Engine --> Metrics[Logs / Metrics]
    end

    subgraph Intelligence[Repository intelligence]
      Loader[Loader] --> Index[AST / Symbol Index]
      Index --> Graph[Import Graph]
      Index --> Context[Ranked Context Builder]
      Context --> Redact[Secret Redaction]
    end

    subgraph Agents[Logical agents]
      Analyzer --> Explorer --> Planner --> Coder
      Tester --> Debugger --> Coder
      Security --> Reviewer --> Evaluator
    end

    subgraph Execution[Execution boundary]
      Worktree[Temporary Worktree / Copy] --> Guard[Path + Command Policy]
      Guard --> Sandbox[Docker / Seatbelt]
      Sandbox --> Tests[Tests / Linters / Type Checks]
    end

    Engine --> Intelligence
    Engine --> Agents
    Engine --> Execution
```

## Component boundaries

### Input boundary

`TaskSpec` carries the title, description, acceptance criteria, repository, allowed operations, test command,
and timeout. CLI Markdown parsing and API validation converge on this schema. API repository paths must be
below `AI_ENGINEER_REPOSITORY_ROOT`; response schemas never reveal absolute host paths.

### Repository intelligence

`RepositoryLoader` recognizes Git metadata only when the supplied directory is the exact repository root;
it never widens the user-authorized scope to an ancestor repository. It compiles `.gitignore`, excludes
known generated/secret directories, skips symlinks, binary files, and files above the byte limit, then
detects languages and build/test/CI files.
`RepositoryIndex` parses Python ASTs and extracts lightweight JavaScript/TypeScript symbols, imports, tests,
and configuration keys. `DependencyGraph` provides one-hop import expansion. `ContextBuilder` ranks only
relevant files and stops at the configured token budget after secret redaction.

The index is intentionally local and deterministic. A future embedding index can be added behind the same
search facade without sending an entire repository to a provider.

### Model boundary

Every provider implements:

```python
class LLMProvider(Protocol):
    name: str
    model: str

    async def generate(self, request: LLMRequest) -> LLMResponse: ...
```

The gateway selects a provider by stage, requests JSON Schema output, validates it with Pydantic, retries
only within a bound, hashes (but does not persist) prompt content, and records provider/model/request IDs,
latency, tokens, and status. OpenAI, Anthropic, and local adapters contain vendor-specific HTTP behavior;
agents do not import them.

### Agent boundary

Agents exchange typed outputs. The analyzer cannot edit. The explorer receives bounded indexed evidence.
The planner names a minimal scope. The coder can only propose a unified diff. The test agent can only use an
allowlisted execution tool. The debugger receives actual failures and prior attempts. The security reviewer
is deterministic. The independent patch reviewer contributes a score, never authority over objective gates.

### Execution boundary

`WorkspaceManager` creates a detached Git worktree when the source is a clean, exact Git root. Dirty,
nested, or non-Git sources are copied without `.git`, secrets, dependency trees, or runtime artifacts and
committed as an isolated baseline. Every generated diff passes path, size, binary, syntax, and
`git apply --check` validation before application.

Commands are token arrays, never shell strings. The command policy runs before Docker/Seatbelt. Results keep
the exact command, exit status, bounded stdout/stderr, duration, timeout, and backend.

### Persistence and evidence

SQLite uses WAL mode and foreign keys. Tables cover runs, agent steps, tool calls, model-call metadata, test
results, patches, and evaluations. Large model prompts and raw secrets are excluded. Runtime artifacts are
written after evaluation and are ignored by Git.

## Concurrency

The API has a global semaphore. Each source repository also has an in-process lock. Every run receives a
unique workspace, database key, artifact directory, logger context, and model-provider instances. This
prevents shared deterministic-provider state or workspace writes across tasks. Distributed deployments need
a database-backed repository lease; the current lock is intentionally documented as process-local.

## Failure semantics

Expected failures use typed exceptions. The engine persists `FAILED` or `CANCELLED`, records the failing
stage, removes only a validated temporary workspace, and leaves the source untouched. An unexpected failure
is converted to a sanitized platform error after its type is persisted; secrets and entire prompts are not
copied into error fields.
