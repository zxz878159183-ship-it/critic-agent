import os
import time
from typing import Any, Dict, List

from dotenv import load_dotenv
from openai import OpenAI

from prompts import VERIFIER_PROMPT


MODEL = "deepseek-v4-pro"
BASE_URL = "https://api.deepseek.com"
TIMEOUT_SECONDS = 60
MAX_NETWORK_RETRIES = 2

INPUT_PRICE = 0.435
INPUT_CACHE_HIT_PRICE = 0.003625
OUTPUT_PRICE = 0.87

_total_cost_usd = 0.0


def _client() -> OpenAI:
    load_dotenv()
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("Missing DEEPSEEK_API_KEY. Copy .env.example to .env and fill your DeepSeek API key.")
    return OpenAI(api_key=api_key, base_url=BASE_URL)


def _usage_value(usage: Any, name: str) -> int:
    value = getattr(usage, name, 0) if usage is not None else 0
    return int(value or 0)


def _cached_tokens(usage: Any) -> int:
    details = getattr(usage, "prompt_tokens_details", None) if usage is not None else None
    value = getattr(details, "cached_tokens", 0) if details is not None else 0
    return int(value or 0)


def _print_usage(usage: Any) -> None:
    global _total_cost_usd

    prompt_tokens = _usage_value(usage, "prompt_tokens")
    completion_tokens = _usage_value(usage, "completion_tokens")
    cached_tokens = min(_cached_tokens(usage), prompt_tokens)
    uncached_tokens = prompt_tokens - cached_tokens

    call_cost = (
        uncached_tokens * INPUT_PRICE
        + cached_tokens * INPUT_CACHE_HIT_PRICE
        + completion_tokens * OUTPUT_PRICE
    ) / 1_000_000
    _total_cost_usd += call_cost

    print(
        "[usage] "
        f"model={MODEL}, "
        f"prompt_tokens={prompt_tokens}, "
        f"cached_prompt_tokens={cached_tokens}, "
        f"completion_tokens={completion_tokens}, "
        f"estimated_cost_usd={call_cost:.6f}, "
        f"total_estimated_cost_usd={_total_cost_usd:.6f}"
    )


def chat_json(messages: List[Dict[str, str]]) -> str:
    client = _client()
    last_error: Exception | None = None

    for attempt in range(MAX_NETWORK_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model="deepseek-v4-pro",
                messages=messages,
                response_format={"type": "json_object"},
                reasoning_effort="high",
                extra_body={"thinking": {"type": "enabled"}},
                timeout=TIMEOUT_SECONDS,
            )
            _print_usage(response.usage)
            content = response.choices[0].message.content
            if not content:
                raise RuntimeError("DeepSeek returned an empty response.")
            return content
        except Exception as exc:
            last_error = exc
            if attempt >= MAX_NETWORK_RETRIES:
                break
            time.sleep(2**attempt)

    raise RuntimeError(f"DeepSeek request failed after retries: {last_error}") from last_error


def chat_text(messages: List[Dict[str, str]]) -> str:
    client = _client()
    last_error: Exception | None = None

    for attempt in range(MAX_NETWORK_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model="deepseek-v4-pro",
                messages=messages,
                reasoning_effort="high",
                extra_body={"thinking": {"type": "enabled"}},
                timeout=TIMEOUT_SECONDS,
            )
            _print_usage(response.usage)
            content = response.choices[0].message.content
            if not content:
                raise RuntimeError("DeepSeek returned an empty response.")
            return content.strip()
        except Exception as exc:
            last_error = exc
            if attempt >= MAX_NETWORK_RETRIES:
                break
            time.sleep(2**attempt)

    raise RuntimeError(f"DeepSeek request failed after retries: {last_error}") from last_error


def verify(contract_json: str) -> str:
    result = chat_text(
        [
            {"role": "system", "content": VERIFIER_PROMPT},
            {"role": "user", "content": contract_json},
        ]
    ).strip()

    if result == "PASS":
        return "PASS"

    lines = [line.strip() for line in result.splitlines() if line.strip()]
    return "\n".join(lines)
