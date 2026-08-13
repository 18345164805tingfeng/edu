from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from knowledge_core.parsing.base import DocumentParser
from knowledge_core.parsing.models import ParsedDocument


@dataclass(frozen=True, slots=True)
class NormalizedArtifact:
    manifest_path: Path
    manifest_sha256: str
    parser_config_hash: str
    block_count: int
    page_count: int | None


class NormalizedDocumentStore:
    schema_version = "knowledge-core.normalized.v1"

    def __init__(self, normalized_dir: Path) -> None:
        self.normalized_dir = normalized_dir.resolve()

    def write(
        self,
        document_version_id: UUID,
        source_sha256: str,
        parser: DocumentParser,
        parsed: ParsedDocument,
        parser_options: dict[str, Any] | None = None,
    ) -> NormalizedArtifact:
        options = parser_options or {}
        config_hash = self.parser_config_hash(parser, options)
        destination = self.normalized_dir / str(document_version_id) / config_hash
        if destination.exists():
            return self._load_existing(destination, source_sha256, parser, config_hash)

        staging_root = self.normalized_dir / ".staging"
        staging_root.mkdir(parents=True, exist_ok=True)
        temporary = staging_root / uuid4().hex
        temporary.mkdir()
        try:
            markdown_path = temporary / "document.md"
            structured_path = temporary / "document.json"
            blocks_path = temporary / "blocks.jsonl"
            self._write_text(markdown_path, parsed.markdown.rstrip() + "\n")
            self._write_json(structured_path, parsed.structured)
            blocks_text = "".join(
                json.dumps(block.as_dict(), ensure_ascii=False, sort_keys=True) + "\n"
                for block in parsed.blocks
            )
            self._write_text(blocks_path, blocks_text)

            manifest = {
                "schema_version": self.schema_version,
                "document_version_id": str(document_version_id),
                "source_sha256": source_sha256,
                "parser": {"name": parser.name, "version": parser.version, "options": options},
                "parser_config_hash": config_hash,
                "generated_at": datetime.now(UTC).isoformat(),
                "page_count": parsed.page_count,
                "block_count": len(parsed.blocks),
                "metadata": parsed.metadata,
                "files": {
                    "document.md": self._sha256(markdown_path),
                    "document.json": self._sha256(structured_path),
                    "blocks.jsonl": self._sha256(blocks_path),
                },
            }
            manifest_path = temporary / "manifest.json"
            self._write_json(manifest_path, manifest)
            manifest_sha256 = self._sha256(manifest_path)

            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(temporary, destination)
            return NormalizedArtifact(
                manifest_path=destination / "manifest.json",
                manifest_sha256=manifest_sha256,
                parser_config_hash=config_hash,
                block_count=len(parsed.blocks),
                page_count=parsed.page_count,
            )
        except Exception:
            if temporary.exists():
                shutil.rmtree(temporary)
            raise

    def read_markdown(
        self,
        manifest_path: Path,
        expected_manifest_sha256: str,
        max_chars: int,
    ) -> str:
        resolved_manifest = manifest_path.resolve(strict=True)
        if not resolved_manifest.is_relative_to(self.normalized_dir):
            raise RuntimeError("Normalized manifest is outside the configured data directory")
        if self._sha256(resolved_manifest) != expected_manifest_sha256:
            raise RuntimeError("Normalized manifest failed integrity verification")
        manifest = json.loads(resolved_manifest.read_text(encoding="utf-8"))
        expected_markdown_hash = manifest.get("files", {}).get("document.md")
        if not isinstance(expected_markdown_hash, str):
            raise RuntimeError("Normalized manifest does not contain document.md")
        markdown_path = resolved_manifest.parent / "document.md"
        if self._sha256(markdown_path) != expected_markdown_hash:
            raise RuntimeError("Normalized document.md failed integrity verification")
        return markdown_path.read_text(encoding="utf-8")[:max_chars]

    @staticmethod
    def parser_config_hash(parser: DocumentParser, options: dict[str, Any]) -> str:
        canonical = json.dumps(
            {"name": parser.name, "version": parser.version, "options": options},
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _load_existing(
        self,
        destination: Path,
        source_sha256: str,
        parser: DocumentParser,
        config_hash: str,
    ) -> NormalizedArtifact:
        manifest_path = destination / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("source_sha256") != source_sha256:
            raise RuntimeError("Existing normalized artifact belongs to a different source")
        if manifest.get("parser_config_hash") != config_hash:
            raise RuntimeError("Existing normalized artifact uses a different parser configuration")
        parser_manifest = manifest.get("parser", {})
        if (
            parser_manifest.get("name") != parser.name
            or parser_manifest.get("version") != parser.version
        ):
            raise RuntimeError("Existing normalized artifact uses a different parser runtime")
        for filename, expected_hash in manifest.get("files", {}).items():
            if self._sha256(destination / filename) != expected_hash:
                raise RuntimeError(
                    f"Normalized artifact `{filename}` failed integrity verification"
                )
        return NormalizedArtifact(
            manifest_path=manifest_path,
            manifest_sha256=self._sha256(manifest_path),
            parser_config_hash=config_hash,
            block_count=int(manifest["block_count"]),
            page_count=manifest.get("page_count"),
        )

    @staticmethod
    def _write_text(path: Path, content: str) -> None:
        with path.open("x", encoding="utf-8", newline="\n") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())

    @classmethod
    def _write_json(cls, path: Path, payload: dict[str, Any]) -> None:
        cls._write_text(
            path,
            json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        )

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as file:
            while block := file.read(1024 * 1024):
                digest.update(block)
        return digest.hexdigest()
