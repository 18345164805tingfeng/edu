from __future__ import annotations

# ruff: noqa: RUF001
import json
from ipaddress import ip_address
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from knowledge_core.classification.models import ClassificationResult


class OllamaClassificationError(RuntimeError):
    """The local Ollama classifier could not return a valid result."""


class OllamaDocumentClassifier:
    name = "ollama"

    def __init__(self, base_url: str, model_name: str, timeout_seconds: float) -> None:
        hostname = urlparse(base_url).hostname
        if hostname != "localhost":
            try:
                is_loopback = hostname is not None and ip_address(hostname).is_loopback
            except ValueError:
                is_loopback = False
            if not is_loopback:
                raise ValueError("Local model URL must use a loopback host")
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds

    def classify(
        self,
        title: str,
        text: str,
        existing_taxonomy: list[dict[str, object]],
    ) -> ClassificationResult:
        schema = ClassificationResult.model_json_schema()
        prompt = (
            "你是本地个人知识库的资料分类器。根据标题与正文，把资料归入学科和课程。"
            "优先复用已有分类；没有合适项时才建议简洁的新名称。最多返回 3 个候选，"
            "按置信度从高到低排列。不要输出教学内容。\n\n"
            f"已有分类：{json.dumps(existing_taxonomy, ensure_ascii=False)}\n\n"
            f"资料标题：{title}\n\n资料正文节选：\n{text}\n\n"
            f"严格按此 JSON Schema 返回：{json.dumps(schema, ensure_ascii=False)}"
        )
        payload = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": 0},
        }
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                body: Any = json.load(response)
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:2000]
            raise OllamaClassificationError(
                f"Local Ollama request failed with HTTP {exc.code}: {detail}"
            ) from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise OllamaClassificationError(f"Local Ollama request failed: {exc}") from exc
        try:
            content = body["message"]["content"]
            return ClassificationResult.model_validate_json(content)
        except (KeyError, TypeError, ValueError) as exc:
            raise OllamaClassificationError(
                "Local model returned invalid classification JSON"
            ) from exc
