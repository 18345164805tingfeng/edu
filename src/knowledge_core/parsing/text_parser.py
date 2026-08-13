from __future__ import annotations

import re
from pathlib import Path

from knowledge_core.parsing.models import ParsedBlock, ParsedDocument


class PlainTextParser:
    name = "plain_text"
    version = "1"
    supported_suffixes = frozenset({".txt", ".md", ".markdown"})

    def parse(self, source: Path, max_file_size: int, max_num_pages: int) -> ParsedDocument:
        del max_num_pages
        if source.stat().st_size > max_file_size:
            raise ValueError(f"Document exceeds parser size limit of {max_file_size} bytes")
        text = source.read_text(encoding="utf-8-sig")
        markdown = text.replace("\r\n", "\n").replace("\r", "\n").strip()
        blocks = self._blocks(markdown)
        return ParsedDocument(
            markdown=markdown,
            structured={"schema": "plain_text.v1", "text": markdown},
            blocks=blocks,
            page_count=None,
            metadata={"encoding": "utf-8"},
        )

    def _blocks(self, markdown: str) -> tuple[ParsedBlock, ...]:
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n", markdown) if part.strip()]
        heading_stack: list[str] = []
        result: list[ParsedBlock] = []
        for ordinal, paragraph in enumerate(paragraphs):
            first_line = paragraph.splitlines()[0]
            heading = re.match(r"^(#{1,6})\s+(.+)$", first_line)
            kind = "text"
            if heading:
                level = len(heading.group(1))
                title = heading.group(2).strip()
                heading_stack = heading_stack[: level - 1]
                heading_stack.append(title)
                kind = "section_header"
            result.append(
                ParsedBlock(
                    ordinal=ordinal,
                    kind=kind,
                    text=paragraph,
                    heading_path=tuple(heading_stack),
                    locator={"paragraph": ordinal},
                )
            )
        return tuple(result)
