from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

from knowledge_core.parsing.docling_parser import DoclingParser
from knowledge_core.parsing.registry import ParserRegistry
from knowledge_core.parsing.text_parser import PlainTextParser


def test_plain_text_parser_preserves_heading_context(tmp_path: Path) -> None:
    source = tmp_path / "lesson.md"
    source.write_text("# 线性代数\n\n矩阵基础。\n\n## 乘法\n\n不满足交换律。", encoding="utf-8")

    parsed = PlainTextParser().parse(source, max_file_size=1024, max_num_pages=100)

    assert [block.kind for block in parsed.blocks] == [
        "section_header",
        "text",
        "section_header",
        "text",
    ]
    assert parsed.blocks[-1].heading_path == ("线性代数", "乘法")


def test_registry_routes_by_original_filename() -> None:
    parser = PlainTextParser()
    registry = ParserRegistry([parser])

    assert registry.select("chapter.MD") is parser


def test_docling_adapter_extracts_provenance(tmp_path: Path) -> None:
    class FakeDocument:
        pages: ClassVar[dict[int, object]] = {1: object(), 2: object()}

        def export_to_markdown(self) -> str:
            return "# 标题\n\n正文"

        def export_to_dict(self) -> dict[str, object]:
            return {"schema_name": "DoclingDocument"}

        def iterate_items(self, traverse_pictures: bool):  # type: ignore[no-untyped-def]
            assert traverse_pictures is True
            bbox = SimpleNamespace(model_dump=lambda mode: {"l": 1, "t": 2})
            yield (
                SimpleNamespace(
                    label=SimpleNamespace(value="section_header"),
                    text="标题",
                    self_ref="#/texts/0",
                    prov=[SimpleNamespace(page_no=1, bbox=bbox)],
                ),
                1,
            )
            yield (
                SimpleNamespace(
                    label=SimpleNamespace(value="text"),
                    text="正文",
                    self_ref="#/texts/1",
                    prov=[SimpleNamespace(page_no=2, bbox=bbox)],
                ),
                2,
            )

    class FakeConverter:
        def convert(  # type: ignore[no-untyped-def]
            self, source: Path, max_file_size: int, max_num_pages: int
        ):
            assert source.name == "sample.pdf"
            assert max_file_size == 2048
            assert max_num_pages == 25
            return SimpleNamespace(
                document=FakeDocument(),
                input=SimpleNamespace(page_count=2),
                status="success",
            )

    source = tmp_path / "sample.pdf"
    source.write_bytes(b"fake")
    parsed = DoclingParser(converter=FakeConverter()).parse(
        source, max_file_size=2048, max_num_pages=25
    )

    assert parsed.page_count == 2
    assert parsed.blocks[1].page_start == 2
    assert parsed.blocks[1].heading_path == ("标题",)
    assert parsed.blocks[1].locator["self_ref"] == "#/texts/1"
