# Tool system

## Contract

Every tool has a stable name, concise description, validated arguments, and async result. `ToolRegistry`
measures duration, redacts/truncates persisted evidence, records status, and increments low-cardinality
metrics. The full in-memory result is returned to the authorized stage; persisted copies are bounded.

| Tool | Capability | Guard |
|---|---|---|
| `read_file` | Up to 500 numbered text lines | Filesystem root, secret path policy |
| `write_file` | One UTF-8 file up to 1 MB | Filesystem root, symlink policy |
| `list_directory` | One directory, 500 entries | No traversal or symlink following |
| `search_repository` | Text, symbols, references, tests | Prebuilt bounded index |
| `run_command` | Allowlisted command | Token parser plus sandbox |
| `run_tests` | Focused/broad tests | Token parser, sandbox, timeout |
| `git_diff` | Current unified diff | Fixed Git arguments |
| `git_status` | Concise status | Fixed Git arguments |
| `static_analysis` | Detected analyzer command | Token parser, sandbox, timeout |

## Why no general shell

Shell grammar turns otherwise safe strings into compound actions. Commands are arrays passed to
`create_subprocess_exec`; `shell=True` is never used. Pipes, redirects, newlines, backticks, substitutions,
and dangerous programs are rejected even if a model includes them inside a nominally allowed command.

Allowing `python` does not allow `python -c`; only `python -m pytest`, `ruff`, `mypy`, and `compileall` are
recognized. The allowlist can be replaced through configuration or dependency injection, and tests cover
malicious examples.

## Evidence truthfulness

Only the execution backend creates an `ExecutionResult`. Agents cannot construct a passing claim through
prose. The test stage derives `passed` from exit code and timeout, stores stdout/stderr, and stops the focused
sequence on the first failure. Static analyzers use the same evidence type.
