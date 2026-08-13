import hashlib
from pathlib import Path

import pytest

from knowledge_core.storage.content_store import ContentAddressedStore, ImportPathError


def _store(tmp_path: Path, import_root: Path, max_size: int = 1024) -> ContentAddressedStore:
    return ContentAddressedStore(
        originals_dir=tmp_path / "objects",
        import_roots=[import_root],
        max_size_bytes=max_size,
        chunk_size=4,
    )


def test_ingest_uses_content_address_and_deduplicates(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    first = inbox / "lesson.txt"
    second = inbox / "lesson.bin"
    content = b"knowledge-core"
    first.write_bytes(content)
    second.write_bytes(content)
    store = _store(tmp_path, inbox)

    first_result = store.ingest(first)
    second_result = store.ingest(second)

    expected_hash = hashlib.sha256(content).hexdigest()
    assert first_result.sha256 == expected_hash
    assert first_result.storage_path == second_result.storage_path
    assert first_result.storage_path.name == "original.txt"
    assert first_result.storage_path.read_bytes() == content
    assert list((tmp_path / "objects").rglob("original*")) == [first_result.storage_path]


def test_rejects_source_outside_allowlisted_roots(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    outside = tmp_path / "private.txt"
    outside.write_text("private", encoding="utf-8")
    store = _store(tmp_path, inbox)

    with pytest.raises(ImportPathError, match="outside configured import roots"):
        store.ingest(outside)


def test_rejects_file_over_size_limit(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    source = inbox / "large.txt"
    source.write_bytes(b"12345")
    store = _store(tmp_path, inbox, max_size=4)

    with pytest.raises(ImportPathError, match="exceeds maximum size"):
        store.ingest(source)
