from __future__ import annotations

import json

import pytest

from knowledge_core.classification.ollama import OllamaDocumentClassifier


def test_ollama_classifier_uses_structured_local_response(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    captured: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self):  # type: ignore[no-untyped-def]
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            content = {
                "candidates": [
                    {
                        "subject_name": "数学",
                        "course_name": "线性代数",
                        "role": "primary",
                        "confidence": 0.9,
                        "rationale": "矩阵内容",
                    }
                ],
                "language_codes": ["zh-CN"],
            }
            return json.dumps(
                {"message": {"content": json.dumps(content, ensure_ascii=False)}}
            ).encode()

    def fake_urlopen(request, timeout):  # type: ignore[no-untyped-def]
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data)
        return FakeResponse()

    monkeypatch.setattr("knowledge_core.classification.ollama.urlopen", fake_urlopen)
    classifier = OllamaDocumentClassifier("http://127.0.0.1:11434", "local-test", 12)

    result = classifier.classify("线性代数", "矩阵乘法", [])

    assert result.candidates[0].subject_name == "数学"
    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    payload = captured["payload"]
    assert isinstance(payload, dict)
    assert payload["model"] == "local-test"
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["format"] == "json"


def test_ollama_classifier_rejects_non_local_model_url() -> None:
    with pytest.raises(ValueError, match="loopback"):
        OllamaDocumentClassifier("https://models.example.com", "remote", 10)
