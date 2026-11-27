"""One function every agent uses to get a schema-validated answer from the LLM.

    result = structured_call("extraction", system=..., prompt=..., schema=ExtractionResult,
                             mock_args={...})

LLM_MODE=claude -> Claude (Anthropic SDK) with structured outputs: the response is
                   constrained to the Pydantic schema and parsed into an instance.
LLM_MODE=mock   -> deterministic offline heuristics in llm/mock.py (tests, offline demo).
"""
from functools import lru_cache
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel

from ..config import get_settings

T = TypeVar("T", bound=BaseModel)

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMError(RuntimeError):
    """User-facing AI failure (shown in the pipeline step and audit log)."""


@lru_cache
def _client() -> anthropic.Anthropic:
    settings = get_settings()
    # Explicit key from .env if given; otherwise the SDK resolves credentials itself
    # (ANTHROPIC_API_KEY env var or an `ant auth login` profile).
    kwargs = {"api_key": settings.anthropic_api_key} if settings.anthropic_api_key else {}
    return anthropic.Anthropic(max_retries=3, timeout=300, **kwargs)


def structured_call(
    task: str,
    *,
    system: str,
    prompt: str,
    schema: type[T],
    mock_args: dict[str, Any],
    max_tokens: int = 16000,
) -> T:
    settings = get_settings()
    if settings.llm_mode == "mock":
        from . import mock
        return schema.model_validate(mock.run(task, **mock_args))
    return _claude_call(system=system, prompt=prompt, schema=schema, max_tokens=max_tokens)


def _claude_call(*, system: str, prompt: str, schema: type[T], max_tokens: int) -> T:
    settings = get_settings()
    try:
        response = _client().beta.messages.parse(
            model=settings.claude_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_format=schema,
            output_config={"effort": settings.claude_effort},
            # If the model declines for policy reasons, retry server-side on a fallback model.
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as e:
        raise LLMError("Anthropic API key is missing or invalid - set ANTHROPIC_API_KEY in .env") from e
    except anthropic.PermissionDeniedError as e:
        raise LLMError(f"Anthropic API permission denied: {e.message}") from e
    except anthropic.NotFoundError as e:
        raise LLMError(f"Model '{settings.claude_model}' not found - check CLAUDE_MODEL") from e
    except anthropic.RateLimitError as e:
        raise LLMError("Anthropic API rate limit reached - wait a minute and retry") from e
    except anthropic.BadRequestError as e:
        raise LLMError(f"Anthropic API rejected the request: {e.message}") from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"Anthropic API error {e.status_code} - retry shortly") from e
    except anthropic.APIConnectionError as e:
        raise LLMError("Could not reach the Anthropic API - check the network connection") from e

    if response.stop_reason == "refusal":
        raise LLMError("The AI declined to process this document")
    if response.stop_reason == "max_tokens":
        raise LLMError("AI response was cut off (document too long for one pass)")
    if response.parsed_output is None:
        raise LLMError("AI response did not match the expected format")
    return response.parsed_output
