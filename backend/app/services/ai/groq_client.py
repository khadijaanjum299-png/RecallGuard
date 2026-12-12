"""GroqCloud API client for Whisper STT and OpenAI-compatible structured JSON chat completions."""

from __future__ import annotations

import requests
import mimetypes
import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_runtime_prefs, get_settings

logger = logging.getLogger("recallguard.groq")

T = TypeVar("T", bound=BaseModel)


class AIUnavailableError(RuntimeError):
    """Structured error when external Groq AI cannot be called or returns invalid output."""

    def __init__(self, reason: str, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.reason = reason  # missing_api_key | external_ai_disabled | quota_exceeded | api_unavailable | invalid_json
        self.message = message
        self.status_code = status_code


def is_external_ai_ready() -> tuple[bool, str]:
    """Return whether external Groq processing is enabled and an API key is configured."""
    prefs = get_runtime_prefs()
    settings = get_settings()
    if not prefs.external_ai_enabled:
        return False, "External AI processing is disabled in Settings."
    if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
        return False, "GROQ_API_KEY is not configured in backend environment."
    return True, "GroqCloud configured and authorized."




async def transcribe_with_groq_whisper(
    file_path: Path,
    *,
    language: Optional[str] = "auto",
    prompt: Optional[str] = None,
) -> Dict[str, Any]:
    """Send audio to Groq Whisper using requests in a background thread."""

    ready, reason_msg = is_external_ai_ready()

    if not ready:
        reason = (
            "external_ai_disabled"
            if "disabled" in reason_msg.lower()
            else "missing_api_key"
        )
        raise AIUnavailableError(reason, reason_msg)

    if not file_path.exists():
        raise AIUnavailableError(
            "api_unavailable",
            f"Audio file not found: {file_path.name}",
        )

    settings = get_settings()
    prefs = get_runtime_prefs()

    url = f"{settings.GROQ_BASE_URL.rstrip('/')}/audio/transcriptions"

    headers = {
        "Authorization": f"Bearer {settings.GROQ_API_KEY.strip()}"
    }

    data = {
        "model": prefs.groq_stt_model or settings.GROQ_STT_MODEL,
        "response_format": "verbose_json",
        "timestamp_granularities[]": ["segment", "word"],
    }

    if language and language != "auto":
        data["language"] = language

    if prompt:
        data["prompt"] = prompt[:400]

    content_type = (
        mimetypes.guess_type(file_path.name)[0]
        or "application/octet-stream"
    )

    max_attempts = 2
    last_exc = None

    for attempt in range(1, max_attempts + 1):
        try:

            def send_request():
                with open(file_path, "rb") as audio_file:
                    files = {
                        "file": (
                            file_path.name,
                            audio_file,
                            content_type,
                        )
                    }

                    return requests.post(
                        url,
                        headers=headers,
                        data=data,
                        files=files,
                        timeout=120,
                    )

            response = await asyncio.to_thread(send_request)

            if response.status_code == 429:
                if attempt < max_attempts:
                    await asyncio.sleep(1.5 * attempt)
                    continue

                raise AIUnavailableError(
                    "quota_exceeded",
                    "Groq Whisper quota or rate limit exceeded (HTTP 429).",
                    status_code=429,
                )

            if response.status_code in (401, 403):
                raise AIUnavailableError(
                    "missing_api_key",
                    "GroqCloud rejected the configured API key.",
                    status_code=response.status_code,
                )

            if response.status_code >= 500:
                if attempt < max_attempts:
                    await asyncio.sleep(attempt)
                    continue

                raise AIUnavailableError(
                    "api_unavailable",
                    f"Groq Whisper server error: HTTP {response.status_code}",
                    status_code=response.status_code,
                )

            if response.status_code >= 400:
                raise AIUnavailableError(
                    "api_unavailable",
                    f"Groq Whisper error: HTTP {response.status_code}: "
                    f"{response.text[:300]}",
                    status_code=response.status_code,
                )

            return response.json()

        except AIUnavailableError:
            raise

        except (requests.Timeout, requests.ConnectionError) as exc:
            last_exc = exc

            if attempt < max_attempts:
                await asyncio.sleep(attempt)
                continue

        except requests.RequestException as exc:
            raise AIUnavailableError(
                "api_unavailable",
                f"Audio upload request failed: {exc}",
            ) from exc

    raise AIUnavailableError(
        "api_unavailable",
        f"Unable to reach Groq Whisper: {last_exc}",
    )


def _compact_schema_dict(obj: Any) -> Any:
    """Recursively strip verbose JSON-schema metadata (title, default) to save prompt tokens."""
    if isinstance(obj, dict):
        return {
            k: _compact_schema_dict(v)
            for k, v in obj.items()
            if k not in ("title", "default", "description")
        }
    if isinstance(obj, list):
        return [_compact_schema_dict(item) for item in obj]
    return obj


def _sanitize_groq_error(status_code: int, raw_text: str) -> str:
    """Convert raw Groq API error text into a concise, professional status explanation."""
    low = (raw_text or "").lower()
    if status_code == 413 or "tokens per minute" in low or "tpm" in low or "request too large" in low:
        return "External AI request exceeded the GroqCloud token-per-minute budget; deterministic fallback applied."
    if status_code == 429 or "rate limit" in low or "rate_limit" in low:
        return "GroqCloud rate limit temporarily reached; deterministic fallback applied."
    if status_code in (401, 403):
        return "GroqCloud authentication failed; deterministic fallback applied."
    if status_code >= 500:
        return f"GroqCloud service temporarily unavailable (HTTP {status_code}); deterministic fallback applied."
    return f"GroqCloud returned an invalid or rejected response (HTTP {status_code}); deterministic fallback applied."


def _is_oversized_or_tpm_limit(status_code: int, raw_text: str) -> bool:
    """Return True if the error indicates single-request size / TPM limit that must not be retried blindly."""
    if status_code == 413:
        return True
    low = (raw_text or "").lower()
    return any(tok in low for tok in ("request too large", "tpm", "tokens per minute", "context_length_exceeded"))


async def structured_chat_completion(
    *,
    system_prompt: str,
    user_prompt: str,
    response_schema: Type[T],
    temperature: float = 0.1,
    schema_guide: Optional[str] = None,
    max_completion_tokens: int = 2200,
) -> tuple[T, str]:
    """Call Groq OpenAI-compatible chat completions and validate strict JSON via Pydantic."""
    ready, reason_msg = is_external_ai_ready()
    if not ready:
        reason = "external_ai_disabled" if "disabled" in reason_msg.lower() else "missing_api_key"
        raise AIUnavailableError(reason, reason_msg)

    settings = get_settings()
    prefs = get_runtime_prefs()
    model_name = prefs.groq_chat_model or settings.GROQ_CHAT_MODEL
    url = f"{settings.GROQ_BASE_URL.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.GROQ_API_KEY.strip()}",
        "Content-Type": "application/json",
    }

    if schema_guide:
        schema_block = schema_guide.strip()
    else:
        compact_schema = _compact_schema_dict(response_schema.model_json_schema())
        schema_block = json.dumps(compact_schema, separators=(",", ":"))

    system_content = (
        f"{system_prompt}\n\n"
        "RULES: Return ONLY valid JSON matching the schema below. "
        "Never invent quotes, timestamps, speakers, dates, or legal citations. "
        "If unsupported by evidence, state 'Insufficient evidence'.\n"
        f"Schema:\n{schema_block}"
    )

    base_messages: List[Dict[str, str]] = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_prompt},
    ]
    messages: List[Dict[str, str]] = list(base_messages)

    max_attempts = 2
    for attempt in range(1, max_attempts + 1):
        payload: Dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "temperature": temperature,
            "max_completion_tokens": max_completion_tokens,
            "response_format": {"type": "json_object"},
        }
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                response = await client.post(url, headers=headers, json=payload)

            resp_text = getattr(response, "text", "") or ""
            resp_headers = getattr(response, "headers", {}) or {}

            if response.status_code in (413, 429):
                if _is_oversized_or_tpm_limit(response.status_code, resp_text):
                    raise AIUnavailableError(
                        "quota_exceeded",
                        _sanitize_groq_error(response.status_code, resp_text),
                        status_code=response.status_code,
                    )
                retry_after_raw = resp_headers.get("retry-after") or resp_headers.get("Retry-After")
                retry_sec = 2.0
                if retry_after_raw:
                    try:
                        retry_sec = float(retry_after_raw)
                    except ValueError:
                        retry_sec = 2.0
                if attempt < max_attempts and retry_sec <= 3.5:
                    await asyncio.sleep(max(0.5, retry_sec))
                    continue
                raise AIUnavailableError(
                    "quota_exceeded",
                    _sanitize_groq_error(response.status_code, resp_text),
                    status_code=response.status_code,
                )
            if response.status_code in (401, 403):
                raise AIUnavailableError(
                    "missing_api_key",
                    _sanitize_groq_error(response.status_code, resp_text),
                    status_code=response.status_code,
                )
            if response.status_code >= 500:
                if attempt < max_attempts:
                    await asyncio.sleep(1.0)
                    continue
                raise AIUnavailableError(
                    "api_unavailable",
                    _sanitize_groq_error(response.status_code, resp_text),
                    status_code=response.status_code,
                )
            if response.status_code >= 400:
                raise AIUnavailableError(
                    "api_unavailable",
                    _sanitize_groq_error(response.status_code, resp_text),
                    status_code=response.status_code,
                )

            raw_json = response.json()
            content = raw_json["choices"][0]["message"]["content"]
            parsed = response_schema.model_validate_json(content)
            return parsed, model_name
        except AIUnavailableError:
            raise
        except (ValidationError, json.JSONDecodeError, KeyError, IndexError) as exc:
            logger.warning("Groq JSON validation failed on attempt %d: %s", attempt, exc)
            if attempt < max_attempts:
                messages = [
                    *base_messages,
                    {
                        "role": "user",
                        "content": f"Fix JSON schema error: {str(exc)[:300]}. Return strictly valid JSON.",
                    },
                ]
                continue
            raise AIUnavailableError(
                "invalid_json",
                "GroqCloud returned output that did not match the required forensic schema; deterministic fallback applied.",
            ) from exc
        except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as exc:
            if attempt < max_attempts:
                await asyncio.sleep(1.0)
                continue
            raise AIUnavailableError(
                "api_unavailable",
                "Unable to reach GroqCloud network endpoint; deterministic fallback applied.",
            ) from exc

    raise AIUnavailableError("api_unavailable", "GroqCloud request could not be completed; deterministic fallback applied.")
