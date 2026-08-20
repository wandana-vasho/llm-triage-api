import json
import re
import os
import time
import logging
from pathlib import Path
from pydantic import ValidationError

from src.llm.schema import TriageOutput
from src.llm.provider import complete, LLMDisabledError, LLMTimeoutError

logger = logging.getLogger("llm.pipeline")

PROMPT_PATH = Path(__file__).parent.parent.parent / "prompts" / "triage-v1.md"
PROMPT_VERSION = "triage-v1"
QUARANTINE_LOG = Path(__file__).parent.parent.parent / "logs" / "quarantine.jsonl"
COST_LOG = Path(__file__).parent.parent.parent / "logs" / "cost.jsonl"

_prompt_cache = None


def _load_prompt() -> str:
    global _prompt_cache
    if _prompt_cache is None:
        _prompt_cache = PROMPT_PATH.read_text()
    return _prompt_cache


def _strip_code_fence(text: str) -> str:
    """Models like to wrap JSON in ```json ... ``` or add commentary before it."""
    text = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence_match:
        return fence_match.group(1)
    brace_match = re.search(r"\{.*\}", text, re.DOTALL)
    if brace_match:
        return brace_match.group(0)
    return text


def _log_cost(usage: dict, repaired: bool):
    COST_LOG.parent.mkdir(exist_ok=True)
    entry = {
        "timestamp": time.time(),
        "prompt_version": PROMPT_VERSION,
        "model": os.environ.get("LLM_MODEL", "unknown"),
        **usage,
        "repaired": repaired,
    }
    with open(COST_LOG, "a") as f:
        f.write(json.dumps(entry) + "\n")


def _quarantine(raw_output: str, input_text: str, error: str):
    QUARANTINE_LOG.parent.mkdir(exist_ok=True)
    entry = {
        "timestamp": time.time(),
        "input": input_text,
        "raw_output": raw_output,
        "error": error,
        "prompt_version": PROMPT_VERSION,
    }
    with open(QUARANTINE_LOG, "a") as f:
        f.write(json.dumps(entry) + "\n")


class TriageFailedError(Exception):
    """Raised when both the original call and the repair retry fail validation."""
    pass


def run_triage(input_text: str) -> TriageOutput:
    system_prompt = _load_prompt()

    raw_text, usage = complete(system_prompt, input_text)
    cleaned = _strip_code_fence(raw_text)

    try:
        parsed = json.loads(cleaned)
        result = TriageOutput.model_validate(parsed)
        _log_cost(usage, repaired=False)
        return result
    except (json.JSONDecodeError, ValidationError) as first_error:
        logger.warning(f"First attempt failed validation: {first_error}. Attempting repair.")

        repair_user_message = (
            f"Your previous answer was rejected for this reason: {first_error}\n"
            f"Your previous answer was: {raw_text}\n"
            "Return only corrected JSON matching the schema."
        )
        try:
            raw_text_2, usage_2 = complete(system_prompt, repair_user_message)
            cleaned_2 = _strip_code_fence(raw_text_2)
            parsed_2 = json.loads(cleaned_2)
            result = TriageOutput.model_validate(parsed_2)
            _log_cost(usage_2, repaired=True)
            return result
        except (json.JSONDecodeError, ValidationError) as second_error:
            _quarantine(raw_text, input_text, str(second_error))
            raise TriageFailedError(
                f"Validation failed after repair attempt: {second_error}"
            )
