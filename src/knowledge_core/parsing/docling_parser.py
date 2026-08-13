from __future__ import annotations

from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from knowledge_core.parsing.base import ParserUnavailableError
from knowledge_core.parsing.models import ParsedBlock, ParsedDocument


class DoclingParser:
    name = "docling"
    supported_suffixes = frozenset(
        {
            ".pdf",
            ".docx",
            ".doc",
            ".pptx",
            ".ppt",
            ".xlsx",
            ".xls",
            ".epub",
            ".html",
            ".htm",
            ".csv",
            ".odt",
            ".ods",
            ".odp",
            ".png",
            ".jpg",
            ".jpeg",
            ".tiff",
            ".webp",
        }
    )

    def __init__(self, converter: Any | None = None) -> None:
        self._converter = converter

    @property
    def version(self) -> str:
        try:
            return version("docling")
        except PackageNotFoundError:
            return "unavailable"

    def _get_converter(self) -> Any:
        if self._converter is not None:
            return self._converter
        try:
            module = import_module("docling.document_converter")
        except ImportError as exc:
            raise ParserUnavailableError(
                "Docling is required for this format; install with `uv sync --extra documents`"
            ) from exc
        self._converter = module.DocumentConverter()
        return self._converter

    def parse(self, source: Path, max_file_size: int, max_num_pages: int) -> ParsedDocument:
        converter = self._get_converter()
        result = converter.convert(
            source,
            max_file_size=max_file_size,
            max_num_pages=max_num_pages,
        )
        document = result.document
        markdown = document.export_to_markdown().strip()
        structured = document.export_to_dict()
        blocks = self._extract_blocks(document)
        page_count = getattr(getattr(result, "input", None), "page_count", None)
        if not isinstance(page_count, int):
            pages = getattr(document, "pages", None)
            page_count = len(pages) if pages is not None else None
        return ParsedDocument(
            markdown=markdown,
            structured=structured,
            blocks=blocks,
            page_count=page_count,
            metadata={"conversion_status": str(getattr(result, "status", "success"))},
        )

    def _extract_blocks(self, document: Any) -> tuple[ParsedBlock, ...]:
        blocks: list[ParsedBlock] = []
        headings: list[str] = []
        for item, level in document.iterate_items(traverse_pictures=True):
            kind = self._label(item)
            text = self._item_text(item, document)
            if not text:
                continue
            if kind in {"title", "section_header"}:
                heading_level = max(1, int(level))
                headings = headings[: heading_level - 1]
                headings.append(text.strip())
            page_start, page_end, provenance = self._provenance(item)
            blocks.append(
                ParsedBlock(
                    ordinal=len(blocks),
                    kind=kind,
                    text=text.strip(),
                    heading_path=tuple(headings),
                    page_start=page_start,
                    page_end=page_end,
                    locator={
                        "self_ref": getattr(item, "self_ref", None),
                        "provenance": provenance,
                    },
                )
            )
        return tuple(blocks)

    @staticmethod
    def _label(item: Any) -> str:
        label = getattr(item, "label", "unknown")
        return str(getattr(label, "value", label))

    @staticmethod
    def _item_text(item: Any, document: Any) -> str:
        text = getattr(item, "text", None)
        if isinstance(text, str):
            return text
        exporter = getattr(item, "export_to_markdown", None)
        if callable(exporter):
            try:
                rendered = exporter(document)
            except TypeError:
                rendered = exporter()
            return rendered if isinstance(rendered, str) else ""
        return ""

    @staticmethod
    def _provenance(item: Any) -> tuple[int | None, int | None, list[dict[str, Any]]]:
        result: list[dict[str, Any]] = []
        pages: list[int] = []
        for provenance in getattr(item, "prov", []) or []:
            page_no = getattr(provenance, "page_no", None)
            if isinstance(page_no, int):
                pages.append(page_no)
            bbox = getattr(provenance, "bbox", None)
            model_dump = getattr(bbox, "model_dump", None)
            if callable(model_dump):
                bbox = model_dump(mode="json")
            result.append({"page_no": page_no, "bbox": bbox})
        return (min(pages) if pages else None, max(pages) if pages else None, result)
