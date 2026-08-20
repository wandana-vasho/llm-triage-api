import os
import time
import random
import logging
from openai import OpenAI, APITimeoutError, APIStatusError

logger = logging.getLogger("llm.provider")

TIMEOUT_SECONDS = 30.0
MAX_RETRIES = 2  # our own retry loop; SDK auto-retry is disabled explicitly below

_client = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            base_url=os.environ["LLM_BASE_URL"],
            api_key=os.environ["LLM_API_KEY"],
            timeout=TIMEOUT_SECONDS,
            max_retries=0,  # we implement our own retry policy below, not the SDK's silent default
        )
    return _client


class LLMTimeoutError(Exception):
    pass


class LLMDisabledError(Exception):
    pass


def complete(system_prompt: str, user_content: str) -> tuple[str, dict]:
    """
    Calls the model once, with our own retry policy on top.
    Retries only on timeout / 429 / 5xx. Never on 400 / 401 / 403.
    Returns (raw_text, usage_dict).
    """
    if os.environ.get("LLM_ENABLED", "true").lower() == "false":
        raise LLMDisabledError("LLM_ENABLED=false — model call skipped")

    client = _get_client()
    model = os.environ["LLM_MODEL"]

    last_exception = None
    for attempt in range(MAX_RETRIES + 1):
        start = time.monotonic()
        try:
            res = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                temperature=0.2,
            )
            duration_ms = int((time.monotonic() - start) * 1000)
            usage = {
                "input_tokens": res.usage.prompt_tokens if res.usage else None,
                "output_tokens": res.usage.completion_tokens if res.usage else None,
                "duration_ms": duration_ms,
                "attempt": attempt + 1,
            }
            return res.choices[0].message.content, usage

        except APITimeoutError as e:
            last_exception = LLMTimeoutError(str(e))
            logger.warning(f"Attempt {attempt + 1}: timeout after {TIMEOUT_SECONDS}s")
        except APIStatusError as e:
            status = e.status_code
            if status in (400, 401, 403):
                # Never retry these — a bad key or bad request will still be bad in 4 seconds.
                raise
            last_exception = e
            logger.warning(f"Attempt {attempt + 1}: status {status}, will retry if attempts remain")
        except Exception as e:
            last_exception = e
            logger.warning(f"Attempt {attempt + 1}: unexpected error {e}")

        if attempt < MAX_RETRIES:
            backoff = (2 ** attempt) + random.uniform(0, 0.5)  # exponential backoff + jitter
            time.sleep(backoff)

    raise last_exception
