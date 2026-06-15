"""Ollama local API adapter — thin wrapper over the /api/chat endpoint.

로컬에서 실행 중인 Ollama 서버(기본 http://localhost:11434)에
chat completion 요청을 보내고 응답 텍스트를 반환한다.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Generator
from typing import Any

import requests

from stockprompt.config import settings

logger = logging.getLogger(__name__)

_TIMEOUT_CONNECT = 5
_TIMEOUT_READ = 300  # 대형 모델(12b+) 생성 시간 여유


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    """Ollama REST API 클라이언트."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int = _TIMEOUT_READ,
    ) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.timeout = timeout

    def _post(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        try:
            resp = requests.post(
                url,
                json=payload,
                timeout=(_TIMEOUT_CONNECT, self.timeout),
            )
            resp.raise_for_status()
        except requests.ConnectionError as e:
            raise OllamaError(
                f"Ollama 서버에 연결할 수 없습니다 ({self.base_url}). "
                "`ollama serve` 가 실행 중인지 확인하세요."
            ) from e
        except requests.Timeout as e:
            raise OllamaError(f"Ollama 응답 시간 초과 ({self.timeout}s)") from e
        except requests.HTTPError as e:
            body = e.response.text[:300] if e.response is not None else ""
            raise OllamaError(f"Ollama HTTP {e.response.status_code}: {body}") from e
        return resp.json()

    def chat(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.3,
    ) -> str:
        """비스트리밍 chat — 전체 응답 문자열 반환."""
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        data = self._post("/api/chat", payload)
        return data.get("message", {}).get("content", "")

    def stream_chat(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.3,
    ) -> Generator[str, None, None]:
        """스트리밍 chat — 응답 토큰을 하나씩 yield 한다."""
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": temperature},
        }
        url = f"{self.base_url}/api/chat"
        try:
            with requests.post(
                url,
                json=payload,
                stream=True,
                timeout=(_TIMEOUT_CONNECT, self.timeout),
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if chunk.get("done"):
                        break
        except requests.ConnectionError as e:
            raise OllamaError(
                f"Ollama 서버에 연결할 수 없습니다 ({self.base_url})."
            ) from e
        except requests.Timeout as e:
            raise OllamaError(f"Ollama 스트리밍 응답 시간 초과 ({self.timeout}s)") from e
        except requests.HTTPError as e:
            body = e.response.text[:300] if e.response is not None else ""
            raise OllamaError(f"Ollama HTTP {e.response.status_code}: {body}") from e

    def is_available(self) -> bool:
        """서버가 살아있는지 간단히 확인."""
        try:
            requests.get(f"{self.base_url}/api/tags", timeout=(_TIMEOUT_CONNECT, 3))
            return True
        except requests.RequestException:
            return False

    def list_models(self) -> list[str]:
        """설치된 모델 이름 목록 반환."""
        try:
            resp = requests.get(
                f"{self.base_url}/api/tags",
                timeout=(_TIMEOUT_CONNECT, 5),
            )
            resp.raise_for_status()
            return [m["name"] for m in resp.json().get("models", [])]
        except requests.RequestException:
            return []

    @staticmethod
    def strip_thinking(text: str) -> str:
        """<think>...</think> 블록 제거."""
        return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
