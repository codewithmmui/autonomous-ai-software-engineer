"""Low-cardinality Prometheus metrics for runs and platform operations."""

from prometheus_client import Counter, Gauge, Histogram

RUNS_TOTAL = Counter("agent_runs_total", "Agent runs accepted")
RUNS_COMPLETED = Counter("agent_runs_completed_total", "Agent runs completed")
RUNS_FAILED = Counter("agent_runs_failed_total", "Agent runs failed")
ACTIVE_RUNS = Gauge("active_runs", "Runs currently active")
STEP_DURATION = Histogram(
    "agent_step_duration_seconds",
    "Agent step latency",
    labelnames=("stage",),
)
RUN_DURATION = Histogram("agent_run_duration_seconds", "End-to-end run latency")
LLM_REQUESTS = Counter("llm_requests_total", "LLM requests", labelnames=("provider", "stage"))
TOOL_CALLS = Counter("tool_calls_total", "Tool calls", labelnames=("tool", "status"))
TEST_RUNS = Counter("test_runs_total", "Test executions", labelnames=("status",))
REPAIR_ATTEMPTS = Counter("repair_attempts_total", "Repair iterations")
TOKENS_USED = Counter("tokens_used_total", "Provider tokens", labelnames=("direction",))
