"""Resource limits shared by sandbox backends."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ResourceLimits:
    cpu_seconds: int = 300
    memory_mb: int = 768
    process_count: int = 128
    output_bytes: int = 100_000
