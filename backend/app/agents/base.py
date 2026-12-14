"""Shared Agno Agent factory, SqliteDb session persistence, fallback chain, and PDF helper."""

from __future__ import annotations

import io
import json
import logging
import re
from collections.abc import Callable, Sequence
from typing import Any, Literal, TypeVar

from agno.agent import Agent
from agno.db.sqlite import SqliteDb
from agno.exceptions import ModelProviderError
from agno.media import File, Image
from agno.models.google import Gemini
from pydantic import BaseModel, ValidationError
from pypdf import PdfReader

from app.config import get_settings

logger = logging.getLogger("student_os.agents")

T = TypeVar("T", bound=BaseModel)

AgentErrorCode = Literal["GEMINI_API_KEY_MISSING", "MODEL_UNAVAILABLE", "PARSE_ERROR"]
RunnerOverride = Callable[
    [str, str, Sequence[Image] | None, Sequence[File] | None, Sequence[Any] | None, str | None],
    Any,
]


class AgentUnavailableError(Exception):
    """Raised when an AI agent cannot run due to missing credentials, outages, or invalid output."""

    def __init__(
        self,
        code: AgentErrorCode,
        message: str,
        fallback_hint: str,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.fallback_hint = fallback_hint


def require_google_api_key() -> str:
    """Return configured GOOGLE_API_KEY / GEMINI_API_KEY or raise a structured fallback error."""
    key = get_settings().google_api_key
    if not key:
        raise AgentUnavailableError(
            code="GEMINI_API_KEY_MISSING",
            message=(
                "GOOGLE_API_KEY is not configured in .env. AI parsing and natural-language "
                "chat features are disabled until an API key is added."
            ),
            fallback_hint=(
                "All deterministic features (manual timetable grid, overrides, auto-scheduler, "
                "subject vault, attendance, and SGPA) remain 100% functional."
            ),
        )
    return key


def get_agno_db() -> SqliteDb:
    """Initialize and return Agno SqliteDb pointing to ./local_data/agno_sessions.db."""
    settings = get_settings()
    settings.agno_db_path.parent.mkdir(parents=True, exist_ok=True)
    return SqliteDb(db_file=str(settings.agno_db_path))


def build_gemini_model(model_id: str, api_key: str) -> Gemini:
    """Build an Agno Gemini model instance configured from environment settings."""
    settings = get_settings()
    return Gemini(
        id=model_id,
        api_key=api_key,
        temperature=0.1,
        timeout=float(settings.gemini_request_timeout_sec),
    )


def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def coerce_structured_output(raw_content: Any, schema_cls: type[T]) -> T:
    """Validate and coerce an Agno run output into the target Pydantic v2 schema."""
    if isinstance(raw_content, schema_cls):
        return raw_content
    if isinstance(raw_content, BaseModel):
        return schema_cls.model_validate(raw_content.model_dump())
    if isinstance(raw_content, dict):
        return schema_cls.model_validate(raw_content)
    if isinstance(raw_content, str):
        candidate = _strip_code_fence(raw_content)
        try:
            parsed = json.loads(candidate)
            return schema_cls.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError) as exc:
            # Try extracting the first JSON object block if prose wrapped it
            match = re.search(r"\{.*\}", candidate, flags=re.DOTALL)
            if match:
                try:
                    return schema_cls.model_validate(json.loads(match.group(0)))
                except (json.JSONDecodeError, ValidationError):
                    pass
            raise AgentUnavailableError(
                code="PARSE_ERROR",
                message=f"Agent output did not conform to {schema_cls.__name__}: {exc}",
                fallback_hint="Try rephrasing the input or enter the details manually.",
            ) from exc

    raise AgentUnavailableError(
        code="PARSE_ERROR",
        message=f"Unexpected agent output type ({type(raw_content).__name__}) for {schema_cls.__name__}.",
        fallback_hint="Retry the request or use manual form entry.",
    )


def _is_retryable_model_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError, ModelProviderError)):
        return True
    msg = str(exc).lower()
    markers = (
        "404",
        "429",
        "500",
        "502",
        "503",
        "504",
        "not found",
        "rate limit",
        "quota",
        "resource_exhausted",
        "overloaded",
        "unavailable",
        "timeout",
        "deadline",
    )
    return any(m in msg for m in markers)


def run_agent_with_fallback(
    *,
    name: str,
    description: str,
    instructions: str | list[str],
    prompt: str,
    output_schema: type[T] | None = None,
    images: list[Image] | None = None,
    files: list[File] | None = None,
    tools: list[Any] | None = None,
    session_id: str | None = None,
    add_history_to_context: bool = False,
    num_history_runs: int = 5,
    runner_override: RunnerOverride | None = None,
) -> tuple[Any, str]:
    """
    Execute an Agno Agent across the env-driven model fallback chain.
    Returns `(content, model_id_used)`.
    """
    api_key = require_google_api_key()
    settings = get_settings()
    model_chain = settings.fallback_model_chain
    if not model_chain:
        raise AgentUnavailableError(
            code="MODEL_UNAVAILABLE",
            message="No GEMINI_MODEL_ID or fallback models configured.",
            fallback_hint="Set GEMINI_MODEL_ID in .env (e.g. gemini-3-flash-preview).",
        )

    agno_db = get_agno_db()
    errors: list[str] = []

    for model_id in model_chain:
        try:
            if runner_override is not None:
                raw_content = runner_override(
                    model_id,
                    prompt,
                    images,
                    files,
                    tools,
                    session_id,
                )
            else:
                model = build_gemini_model(model_id=model_id, api_key=api_key)
                agent = Agent(
                    name=name,
                    model=model,
                    db=agno_db,
                    session_id=session_id,
                    add_history_to_context=add_history_to_context,
                    num_history_runs=num_history_runs,
                    tools=tools,
                    description=description,
                    instructions=instructions,
                    markdown=False,
                    output_schema=output_schema,
                )
                run_output = agent.run(
                    input=prompt,
                    images=images,
                    files=files,
                    session_id=session_id,
                )
                raw_content = run_output.content

            if output_schema is not None:
                validated = coerce_structured_output(raw_content, output_schema)
                return validated, model_id
            return str(raw_content or "").strip(), model_id

        except AgentUnavailableError:
            raise
        except Exception as exc:
            err_label = f"{model_id}: {type(exc).__name__} ({exc})"
            errors.append(err_label)
            if _is_retryable_model_error(exc):
                logger.warning("Agno model '%s' failed; trying next fallback. Error: %s", model_id, exc)
                continue
            # Non-retryable client/auth error
            logger.error("Agno model '%s' encountered non-retryable error: %s", model_id, exc)
            raise AgentUnavailableError(
                code="MODEL_UNAVAILABLE",
                message=f"Gemini request failed on '{model_id}': {exc}",
                fallback_hint="Check GOOGLE_API_KEY validity and GEMINI_MODEL_ID in .env, or use manual controls.",
            ) from exc

    raise AgentUnavailableError(
        code="MODEL_UNAVAILABLE",
        message=f"All configured Gemini models failed ({'; '.join(errors)}).",
        fallback_hint="Retry shortly, adjust GEMINI_MODEL_ID in .env, or use manual forms.",
    )


def extract_pdf_text_snippet(pdf_bytes: bytes, max_chars: int = 12000) -> str:
    """Safely extract text from PDF bytes using pypdf without crashing on scanned/corrupt files."""
    if not pdf_bytes:
        return ""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        chunks: list[str] = []
        total = 0
        for page in reader.pages:
            text = (page.extract_text() or "").strip()
            if not text:
                continue
            chunks.append(text)
            total += len(text)
            if total >= max_chars:
                break
        combined = "\n\n".join(chunks)
        return combined[:max_chars]
    except Exception as exc:
        logger.debug("PDF text extraction failed (likely image-only PDF): %s", exc)
        return ""
