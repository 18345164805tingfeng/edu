from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ParsedBlock:
    ordinal: int
    kind: str
    text: str
    heading_path: tuple[str, ...] = ()
    page_start: int | None = None
    page_end: int | None = None
    locator: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ordinal": self.ordinal,
            "kind": self.kind,
            "text": self.text,
            "heading_path": list(self.heading_path),
            "page_start": self.page_start,
            "page_end": self.page_end,
            "locator": self.locator,
        }


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    markdown: str
    structured: dict[str, Any]
    blocks: tuple[ParsedBlock, ...]
    page_count: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
