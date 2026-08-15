"""Search facade exposed to agents and tools."""

from ai_engineer.core.types import SearchHit, SymbolRecord
from ai_engineer.repository.indexer import RepositoryIndex


class RepositorySearch:
    def __init__(self, index: RepositoryIndex) -> None:
        self.index = index

    def find_symbol(self, name: str) -> list[SymbolRecord]:
        return self.index.find_symbol(name)

    def find_references(self, name: str) -> list[SearchHit]:
        return self.index.find_references(name)

    def search_text(self, text: str) -> list[SearchHit]:
        return self.index.search_text(text)

    def find_related_tests(self, topic: str) -> list[SearchHit]:
        return self.index.find_related_tests(topic)
