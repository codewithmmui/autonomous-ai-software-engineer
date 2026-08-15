"""Approximate file-level Python import graph for context expansion."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from ai_engineer.repository.indexer import RepositoryIndex


class DependencyGraph:
    def __init__(self, index: RepositoryIndex) -> None:
        self.edges: dict[str, set[str]] = defaultdict(set)
        module_paths = self._module_paths(index.contents)
        for source, imports in index.imports.items():
            for imported in imports:
                target = self._resolve_import(imported, module_paths)
                if target and target != source:
                    self.edges[source].add(target)

    @staticmethod
    def _module_paths(contents: dict[str, str]) -> dict[str, str]:
        result: dict[str, str] = {}
        for path in contents:
            if not path.endswith((".py", ".pyi")):
                continue
            module = path.removesuffix(".py").removesuffix(".pyi").replace("/", ".")
            module = module.removesuffix(".__init__")
            result[module] = path
            if "/src/" in f"/{path}":
                after_src = path.split("src/", 1)[1]
                module = after_src.removesuffix(".py").removesuffix(".pyi").replace("/", ".")
                result[module.removesuffix(".__init__")] = path
        return result

    @staticmethod
    def _resolve_import(imported: str, module_paths: dict[str, str]) -> str | None:
        if imported in module_paths:
            return module_paths[imported]
        candidates = [path for module, path in module_paths.items() if module.endswith(imported)]
        return min(candidates, key=lambda value: len(Path(value).parts)) if candidates else None

    def neighbors(self, path: str, depth: int = 1) -> set[str]:
        found: set[str] = set()
        frontier = {path}
        reverse: dict[str, set[str]] = defaultdict(set)
        for source, targets in self.edges.items():
            for target in targets:
                reverse[target].add(source)
        for _ in range(max(depth, 0)):
            next_frontier: set[str] = set()
            for node in frontier:
                next_frontier.update(self.edges.get(node, set()))
                next_frontier.update(reverse.get(node, set()))
            next_frontier -= found
            found.update(next_frontier)
            frontier = next_frontier
        found.discard(path)
        return found
