from __future__ import annotations

from typing import Protocol

from knowledge_core.classification.models import ClassificationResult


class DocumentClassifier(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    def classify(
        self,
        title: str,
        text: str,
        existing_taxonomy: list[dict[str, object]],
    ) -> ClassificationResult: ...
