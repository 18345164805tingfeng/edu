from __future__ import annotations

from pathlib import Path
from typing import Protocol

from knowledge_core.parsing.models import ParsedDocument


class DocumentParser(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def version(self) -> str: ...

    @property
    def supported_suffixes(self) -> frozenset[str]: ...

    def parse(self, source: Path, max_file_size: int, max_num_pages: int) -> ParsedDocument: ...


class ParserUnavailableError(RuntimeError):
    """A parser is selected but its optional runtime is not installed."""


class UnsupportedDocumentError(ValueError):
    """No configured parser can process this document type."""
