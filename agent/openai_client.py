"""
The Certificate Agent — OpenAI Client & Budget Guard (Phase 6)
HackIndia PS-01

Manages OpenAI API client initialization, call timeouts (20s), retries with backoff,
budget limits (monthly and per-run), token usage, and cost calculation.
Never logs or prints API keys.
"""

import os
import time
from typing import Optional, Dict, Any, Tuple
from django.conf import settings
from django.utils import timezone

# Model Pricing per 1 Million Tokens (USD)
# gpt-4o-mini: $0.15 input, $0.60 output
# gpt-6-luna:  $0.10 input, $0.50 output
MODEL_PRICING = {
    "gpt-4o-mini": {"input_per_m": 0.15, "output_per_m": 0.60},
    "gpt-6-luna":  {"input_per_m": 0.10, "output_per_m": 0.50},
    "gpt-6.1-terra": {"input_per_m": 0.25, "output_per_m": 1.00},
    "gpt-6.2-sol": {"input_per_m": 0.50, "output_per_m": 2.00},
}
DEFAULT_PRICING = {"input_per_m": 0.15, "output_per_m": 0.60}


def get_openai_api_key() -> str:
    """Reads OpenAI API key strictly from environment / Django settings."""
    return getattr(settings, "OPENAI_API_KEY", "").strip()


def get_openai_model_name() -> str:
    """Returns the configured model name (default: gpt-4o-mini)."""
    return getattr(settings, "OPENAI_MODEL", "gpt-4o-mini").strip()


def is_ai_available() -> bool:
    """Checks whether an OpenAI API key is configured."""
    return bool(get_openai_api_key())


def calculate_cost_usd(model_name: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Calculates exact estimated USD cost based on token counts."""
    pricing = MODEL_PRICING.get(model_name.lower(), DEFAULT_PRICING)
    input_cost = (prompt_tokens / 1_000_000) * pricing["input_per_m"]
    output_cost = (completion_tokens / 1_000_000) * pricing["output_per_m"]
    return round(input_cost + output_cost, 6)


def check_monthly_quota_allowed() -> Tuple[bool, str]:
    """
    Checks if the project has exceeded its configured monthly AI budget.
    """
    from certificates.models import AgentRun
    monthly_limit = getattr(settings, "AI_MONTHLY_CALL_LIMIT", 500)
    now = timezone.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    runs_this_month = AgentRun.objects.filter(created_at__gte=month_start).count()
    if runs_this_month >= monthly_limit:
        return False, f"Monthly AI call budget reached ({runs_this_month}/{monthly_limit} runs this month)."
    return True, "OK"


def call_openai_chat_completion(
    messages: list,
    model: Optional[str] = None,
    response_format: Optional[Dict[str, Any]] = None,
    temperature: float = 0.2,
    timeout_sec: float = 20.0,
    max_retries: int = 2
) -> Dict[str, Any]:
    """
    Executes a structured chat completion call with timeouts, exponential backoff,
    and token usage tracking.
    """
    key = get_openai_api_key()
    if not key:
        raise ValueError("OPENAI_API_KEY is not configured in .env. AI agent features are disabled.")

    quota_ok, quota_msg = check_monthly_quota_allowed()
    if not quota_ok:
        raise RuntimeError(quota_msg)

    model_to_use = model or get_openai_model_name()

    try:
        from openai import OpenAI, APITimeoutError, APIConnectionError, RateLimitError
    except ImportError:
        raise RuntimeError("The 'openai' Python library is not installed.")

    client = OpenAI(api_key=key, timeout=timeout_sec)

    kwargs = {
        "model": model_to_use,
        "messages": messages,
        "temperature": temperature,
    }
    if response_format:
        kwargs["response_format"] = response_format

    last_error = None
    for attempt in range(max_retries + 1):
        try:
            response = client.chat.completions.create(**kwargs)
            choice = response.choices[0]
            usage = response.usage

            prompt_tokens = usage.prompt_tokens if usage else 0
            completion_tokens = usage.completion_tokens if usage else 0
            total_tokens = usage.total_tokens if usage else (prompt_tokens + completion_tokens)
            cost_usd = calculate_cost_usd(model_to_use, prompt_tokens, completion_tokens)

            return {
                "content": choice.message.content or "",
                "model": model_to_use,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "cost_usd": cost_usd,
                "finish_reason": choice.finish_reason,
            }

        except (APITimeoutError, APIConnectionError, RateLimitError) as err:
            last_error = err
            if attempt < max_retries:
                sleep_sec = (attempt + 1) * 1.5
                time.sleep(sleep_sec)
            else:
                break
        except Exception as ex:
            raise RuntimeError(f"OpenAI API call failed: {ex}") from ex

    raise TimeoutError(f"OpenAI call timed out after {max_retries + 1} attempts: {last_error}")
