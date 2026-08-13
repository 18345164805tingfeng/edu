from __future__ import annotations

from pathlib import Path

from knowledge_core.parsing.base import DocumentParser, UnsupportedDocumentError
from knowledge_core.parsing.docling_parser import DoclingParser
from knowledge_core.parsing.text_parser import PlainTextParser


class ParserRegistry:
    def __init__(self, parsers: list[DocumentParser]) -> None:
        self._by_suffix: dict[str, DocumentParser] = {}
        for parser in parsers:
            for suffix in parser.supported_suffixes:
                self._by_suffix[suffix.lower()] = parser

    def select(self, filename: str | Path) -> DocumentParser:
        suffix = Path(filename).suffix.lower()
        parser = self._by_suffix.get(suffix)
        if parser is None:
            raise UnsupportedDocumentError(f"No parser is configured for extension `{suffix}`")
        return parser


def build_default_registry() -> ParserRegistry:
    return ParserRegistry([PlainTextParser(), DoclingParser()])
