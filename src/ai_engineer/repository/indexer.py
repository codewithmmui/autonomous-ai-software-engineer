"""Lightweight symbol and import index without repository-wide prompt expansion."""

from __future__ import annotations

import ast
import json
import re
import tomllib
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

from ai_engineer.core.types import SearchHit, SymbolKind, SymbolRecord
from ai_engineer.repository.loader import RepositoryFile, RepositoryLoader


class RepositoryIndex:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.symbols: list[SymbolRecord] = []
        self.contents: dict[str, str] = {}
        self.imports: dict[str, set[str]] = defaultdict(set)
        self._by_name: dict[str, list[SymbolRecord]] = defaultdict(list)

    @classmethod
    def build(cls, loader: RepositoryLoader) -> RepositoryIndex:
        index = cls(loader.root)
        for item in loader.files():
            index._index_file(item)
        return index

    def _index_file(self, item: RepositoryFile) -> None:
        try:
            content = item.absolute_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        self.contents[item.path] = content
        if item.absolute_path.suffix in {".py", ".pyi"}:
            self._index_python(item.path, content)
        elif item.absolute_path.suffix in {".js", ".jsx", ".ts", ".tsx"}:
            self._index_javascript(item.path, content)
        elif item.absolute_path.suffix in {".yaml", ".yml", ".json", ".toml"}:
            self._index_config(item.path, content, item.absolute_path.suffix)

    def _add(self, symbol: SymbolRecord) -> None:
        self.symbols.append(symbol)
        self._by_name[symbol.name].append(symbol)

    def _index_python(self, path: str, content: str) -> None:
        try:
            tree = ast.parse(content)
        except SyntaxError:
            return
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = SymbolKind.TEST if node.name.startswith("test_") else SymbolKind.FUNCTION
                self._add(SymbolRecord(name=node.name, kind=kind, path=path, line=node.lineno))
            elif isinstance(node, ast.ClassDef):
                self._add(
                    SymbolRecord(name=node.name, kind=SymbolKind.CLASS, path=path, line=node.lineno)
                )
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    self.imports[path].add(alias.name)
                    self._add(
                        SymbolRecord(
                            name=alias.name, kind=SymbolKind.IMPORT, path=path, line=node.lineno
                        )
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                self.imports[path].add(node.module)
                self._add(
                    SymbolRecord(
                        name=node.module, kind=SymbolKind.IMPORT, path=path, line=node.lineno
                    )
                )

    def _index_javascript(self, path: str, content: str) -> None:
        patterns = (
            (
                SymbolKind.FUNCTION,
                re.compile(
                    r"\b(?:function|const|let)\s+([A-Za-z_$][\w$]*)\s*(?:=\s*)?(?:async\s*)?\("
                ),
            ),
            (SymbolKind.CLASS, re.compile(r"\bclass\s+([A-Za-z_$][\w$]*)")),
            (SymbolKind.IMPORT, re.compile(r"\bfrom\s+['\"]([^'\"]+)['\"]")),
            (SymbolKind.TEST, re.compile(r"\b(?:test|it)\s*\(\s*['\"]([^'\"]+)['\"]")),
        )
        for kind, pattern in patterns:
            for match in pattern.finditer(content):
                line = content.count("\n", 0, match.start()) + 1
                name = match.group(1)
                self._add(SymbolRecord(name=name, kind=kind, path=path, line=line))
                if kind is SymbolKind.IMPORT:
                    self.imports[path].add(name)

    def _index_config(self, path: str, content: str, suffix: str) -> None:
        try:
            if suffix == ".json":
                data = json.loads(content)
            elif suffix == ".toml":
                data = tomllib.loads(content)
            else:
                data = yaml.safe_load(content)
        except (ValueError, yaml.YAMLError):
            return
        self._walk_config(path, data)

    def _walk_config(self, path: str, value: Any, prefix: str = "") -> None:
        if not isinstance(value, dict):
            return
        for key, child in value.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            self._add(SymbolRecord(name=name, kind=SymbolKind.CONFIG, path=path, line=1))
            if len(name.split(".")) < 5:
                self._walk_config(path, child, name)

    def find_symbol(self, name: str) -> list[SymbolRecord]:
        exact = list(self._by_name.get(name, []))
        if exact:
            return exact
        lowered = name.casefold()
        return [symbol for symbol in self.symbols if lowered in symbol.name.casefold()]

    def find_references(self, name: str, limit: int = 100) -> list[SearchHit]:
        return self.search_text(name, limit=limit)

    def search_text(self, query: str, *, limit: int = 100) -> list[SearchHit]:
        if not query:
            return []
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        hits: list[SearchHit] = []
        for path, content in self.contents.items():
            for line_number, line in enumerate(content.splitlines(), start=1):
                if pattern.search(line):
                    hits.append(SearchHit(path=path, line=line_number, text=line[:500]))
                    if len(hits) >= limit:
                        return hits
        return hits

    def find_related_tests(self, query: str, limit: int = 100) -> list[SearchHit]:
        terms = [term for term in re.findall(r"[A-Za-z_][A-Za-z0-9_]+", query) if len(term) > 2]
        hits: list[SearchHit] = []
        for path, content in self.contents.items():
            if "test" not in path.casefold() and "spec" not in path.casefold():
                continue
            for line_number, line in enumerate(content.splitlines(), start=1):
                score = sum(term.casefold() in line.casefold() for term in terms)
                if score:
                    hits.append(
                        SearchHit(path=path, line=line_number, text=line[:500], score=float(score))
                    )
        return sorted(hits, key=lambda item: (-item.score, item.path, item.line))[:limit]
