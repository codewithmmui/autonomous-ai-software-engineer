# Evaluation task format

Each task identifies an immutable buggy snapshot, a task description, visible test command, and expected
behavior. `scripts/benchmark.py` executes configured tasks only when a real model provider is available.
It records measured runs; it never substitutes invented benchmark numbers. Hidden tests can be mounted by
a private benchmark harness without changing the public task schema.
