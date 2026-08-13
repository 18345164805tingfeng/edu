from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest

from knowledge_core.parsing.models import ParsedBlock, ParsedDocument
from knowledge_core.parsing.text_parser import PlainTextParser
from knowledge_core.storage.normalized_store import NormalizedDocumentStore


def _parsed() -> ParsedDocument:
    return ParsedDocument(
        markdown="# 标题\n\n正文",
        structured={"title": "标题"},
        blocks=(
            ParsedBlock(
                ordinal=0,
                kind="section_header",
                text="# 标题",
                heading_path=("标题",),
                locator={"paragraph": 0},
            ),
            ParsedBlock(
                ordinal=1,
                kind="text",
                text="正文",
                heading_path=("标题",),
                locator={"paragraph": 1},
            ),
        ),
        metadata={"encoding": "utf-8"},
    )


def test_normalized_store_writes_and_reuses_verified_artifact(tmp_path: Path) -> None:
    store = NormalizedDocumentStore(tmp_path / "normalized")
    parser = PlainTextParser()
    version_id = uuid4()

    first = store.write(version_id, "a" * 64, parser, _parsed())
    second = store.write(version_id, "a" * 64, parser, _parsed())

    assert first == second
    manifest = json.loads(first.manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "knowledge-core.normalized.v1"
    assert manifest["block_count"] == 2
    assert (first.manifest_path.parent / "document.md").exists()
    assert (first.manifest_path.parent / "document.json").exists()
    assert (first.manifest_path.parent / "blocks.jsonl").exists()


def test_normalized_store_detects_corruption(tmp_path: Path) -> None:
    store = NormalizedDocumentStore(tmp_path / "normalized")
    parser = PlainTextParser()
    version_id = uuid4()
    artifact = store.write(version_id, "b" * 64, parser, _parsed())
    (artifact.manifest_path.parent / "document.md").write_text("corrupt", encoding="utf-8")

    with pytest.raises(RuntimeError, match="integrity verification"):
        store.write(version_id, "b" * 64, parser, _parsed())


def test_normalized_store_reads_verified_markdown_with_limit(tmp_path: Path) -> None:
    store = NormalizedDocumentStore(tmp_path / "normalized")
    artifact = store.write(uuid4(), "c" * 64, PlainTextParser(), _parsed())

    markdown = store.read_markdown(artifact.manifest_path, artifact.manifest_sha256, 4)

    assert markdown == "# 标题"
