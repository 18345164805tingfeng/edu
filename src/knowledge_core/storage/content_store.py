from __future__ import annotations

import hashlib
import mimetypes
import os
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


class ImportPathError(ValueError):
    """The source cannot be imported under the configured policy."""


class SourceChangedError(RuntimeError):
    """The source changed while it was being copied."""


@dataclass(frozen=True, slots=True)
class StoredContent:
    sha256: str
    size_bytes: int
    mime_type: str
    storage_path: Path
    original_filename: str
    source_mtime_ns: int


class ContentAddressedStore:
    def __init__(
        self,
        originals_dir: Path,
        import_roots: list[Path],
        max_size_bytes: int,
        chunk_size: int = 1024 * 1024,
    ) -> None:
        self.originals_dir = originals_dir.resolve()
        self.import_roots = [root.resolve() for root in import_roots]
        self.max_size_bytes = max_size_bytes
        self.chunk_size = chunk_size

    def validate_source(self, source: Path) -> Path:
        if not self.import_roots:
            raise ImportPathError("No import roots are configured")
        try:
            resolved = source.resolve(strict=True)
        except FileNotFoundError as exc:
            raise ImportPathError("Source file does not exist") from exc
        if not resolved.is_file():
            raise ImportPathError("Source path is not a regular file")
        if not any(resolved.is_relative_to(root) for root in self.import_roots):
            raise ImportPathError("Source path is outside configured import roots")
        size = resolved.stat().st_size
        if size > self.max_size_bytes:
            raise ImportPathError(
                f"Source file exceeds maximum size of {self.max_size_bytes} bytes"
            )
        return resolved

    def ingest(self, source: Path) -> StoredContent:
        resolved = self.validate_source(source)
        before = resolved.stat()
        staging = self.originals_dir / ".staging"
        staging.mkdir(parents=True, exist_ok=True)
        temporary = staging / f"{uuid4().hex}.part"
        digest = hashlib.sha256()
        copied = 0
        try:
            with resolved.open("rb") as source_file, temporary.open("xb") as target_file:
                while block := source_file.read(self.chunk_size):
                    digest.update(block)
                    target_file.write(block)
                    copied += len(block)
                target_file.flush()
                os.fsync(target_file.fileno())

            after = resolved.stat()
            if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
                raise SourceChangedError("Source file changed during import")

            sha256 = digest.hexdigest()
            destination = self.originals_dir / sha256[:2] / sha256[2:4] / sha256
            destination.mkdir(parents=True, exist_ok=True)
            existing = sorted(
                path for path in destination.iterdir() if path.is_file() and path.stem == "original"
            )
            final_path = (
                existing[0] if existing else destination / f"original{resolved.suffix.lower()}"
            )
            if existing:
                temporary.unlink()
                if self._hash_file(final_path) != sha256:
                    raise RuntimeError("Stored content failed integrity verification")
            else:
                os.replace(temporary, final_path)

            mime_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
            return StoredContent(
                sha256=sha256,
                size_bytes=copied,
                mime_type=mime_type,
                storage_path=final_path,
                original_filename=resolved.name,
                source_mtime_ns=after.st_mtime_ns,
            )
        except Exception:
            if temporary.exists():
                temporary.unlink()
            raise

    def _hash_file(self, path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as file:
            while block := file.read(self.chunk_size):
                digest.update(block)
        return digest.hexdigest()

    def clear_staging_file(self, path: Path) -> None:
        """Remove a known staging file; exposed for maintenance tooling."""
        staging = (self.originals_dir / ".staging").resolve()
        resolved = path.resolve()
        if resolved.parent != staging or resolved.suffix != ".part":
            raise ImportPathError("Refusing to remove a path outside the staging directory")
        resolved.unlink(missing_ok=True)
