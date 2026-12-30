"""Cliente LLM unificado (OpenRouter / Gemini API) com Structured Outputs via Pydantic."""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
from pathlib import Path
from typing import Any, Literal, Optional, Protocol, TypeVar

import httpx
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

LLMProvider = Literal["openrouter", "gemini"]

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


class LLMClientError(RuntimeError):
    """Erro de comunicação ou parsing do cliente LLM."""


class StructuredLLMClient(Protocol):
    """Interface mínima consumida pelos 4 agentes (facilita mocks em testes)."""

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.2,
        agent_name: str = "",
    ) -> T: ...


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    return cleaned


def _extract_json_object(raw_text: str) -> str:
    cleaned = _strip_json_fences(raw_text)
    if cleaned.startswith("{") and cleaned.endswith("}"):
        return cleaned
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


class UnifiedLLMClient:
    """Cliente síncrono compatível com OpenRouter e Google Gemini API (Structured Outputs)."""

    def __init__(
        self,
        *,
        provider: Optional[LLMProvider] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout_s: float = 120.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        env_provider = os.getenv("TIPLABS_LLM_PROVIDER", "").strip().lower()
        if provider is not None:
            self.provider: LLMProvider = provider
        elif env_provider in ("openrouter", "gemini"):
            self.provider = env_provider  # type: ignore[assignment]
        elif os.getenv("GEMINI_API_KEY"):
            self.provider = "gemini"
        elif os.getenv("OPENROUTER_API_KEY"):
            self.provider = "openrouter"
        else:
            self.provider = "gemini"

        if self.provider == "openrouter":
            self.api_key = api_key or os.getenv("OPENROUTER_API_KEY", "")
            self.model = model or os.getenv(
                "OPENROUTER_MODEL", "openai/gpt-4o-mini"
            )
            self.base_url = os.getenv(
                "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
            ).rstrip("/")
        else:
            self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
            self.model = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
            self.base_url = os.getenv(
                "GEMINI_BASE_URL",
                "https://generativelanguage.googleapis.com/v1beta",
            ).rstrip("/")

        self.timeout_s = timeout_s
        self._http_client = http_client

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.2,
        agent_name: str = "",
        image_paths: Optional[list[Path]] = None,
    ) -> T:
        if not self.api_key:
            key_name = (
                "OPENROUTER_API_KEY"
                if self.provider == "openrouter"
                else "GEMINI_API_KEY"
            )
            raise LLMClientError(
                f"Chave de API não configurada para o provedor '{self.provider}'. "
                f"Defina a variável de ambiente {key_name}."
            )

        schema = response_model.model_json_schema()

        if self.provider == "openrouter":
            raw_content = self._call_openrouter(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema_name=response_model.__name__,
                schema=schema,
                temperature=temperature,
                image_paths=image_paths or [],
            )
        else:
            raw_content = self._call_gemini(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=schema,
                temperature=temperature,
                image_paths=image_paths or [],
            )

        json_payload = _extract_json_object(raw_content)
        try:
            return response_model.model_validate_json(json_payload)
        except Exception as exc:
            raise LLMClientError(
                f"[{agent_name or response_model.__name__}] Falha ao validar JSON estruturado: {exc}"
            ) from exc

    def generate_structured_multimodal(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        image_paths: list[Path],
        response_model: type[T],
        temperature: float = 0.1,
        agent_name: str = "",
    ) -> T:
        return self.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=response_model,
            temperature=temperature,
            agent_name=agent_name,
            image_paths=image_paths,
        )

    def _post_json(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> dict[str, Any]:
        import time

        last_resp = None
        for attempt in range(3):
            if self._http_client is not None:
                resp = self._http_client.post(url, json=payload, headers=headers)
            else:
                with httpx.Client(timeout=self.timeout_s) as client:
                    resp = client.post(url, json=payload, headers=headers)
            last_resp = resp
            if resp.status_code in (429, 503) and attempt < 2:
                time.sleep(2.5 * (attempt + 1))
                continue
            break

        assert last_resp is not None
        if last_resp.status_code >= 400:
            raise LLMClientError(
                f"Erro HTTP {last_resp.status_code} ao chamar {self.provider}: {last_resp.text[:500]}"
            )
        return last_resp.json()

    def _call_openrouter(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        schema: dict[str, Any],
        temperature: float,
        image_paths: list[Path],
    ) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL", "https://tiplabs.local"),
            "X-Title": os.getenv("OPENROUTER_APP_NAME", "TipLabs 2.0"),
        }
        if image_paths:
            user_content: Any = [{"type": "text", "text": user_prompt}]
            for img_path in image_paths:
                mime = mimetypes.guess_type(str(img_path))[0] or "image/png"
                b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
                user_content.append(
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}
                )
        else:
            user_content = user_prompt

        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        data = self._post_json(url, payload, headers)
        try:
            content = data["choices"][0]["message"]["content"]
            if isinstance(content, list):
                return "".join(part.get("text", "") for part in content if isinstance(part, dict))
            return str(content)
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMClientError(
                f"Resposta inesperada do OpenRouter: {json.dumps(data)[:400]}"
            ) from exc

    def _call_gemini(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
        temperature: float,
        image_paths: list[Path],
    ) -> str:
        url = f"{self.base_url}/models/{self.model}:generateContent?key={self.api_key}"
        headers = {"Content-Type": "application/json"}
        user_parts: list[dict[str, Any]] = [{"text": user_prompt}]
        for img_path in image_paths:
            mime = mimetypes.guess_type(str(img_path))[0] or "image/png"
            b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
            user_parts.append({"inlineData": {"mimeType": mime, "data": b64}})

        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": user_parts}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
            },
        }
        data = self._post_json(url, payload, headers)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(str(p.get("text", "")) for p in parts)
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMClientError(
                f"Resposta inesperada da Gemini API: {json.dumps(data)[:400]}"
            ) from exc
