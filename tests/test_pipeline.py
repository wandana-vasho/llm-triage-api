"""
Tests the parse -> validate -> repair -> quarantine logic with a mocked
provider, since real model calls need a real OpenRouter key (Stage 0/2
happen on the developer's own machine, not in this test environment).
"""
import os
import sys
import json
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent))
os.environ.setdefault("LLM_BASE_URL", "https://openrouter.ai/api/v1")
os.environ.setdefault("LLM_API_KEY", "fake-key-for-tests")
os.environ.setdefault("LLM_MODEL", "openrouter/free")
os.environ["LLM_ENABLED"] = "true"
os.environ["LLM_STUB"] = "0"

from src.llm.pipeline import run_triage, TriageFailedError, QUARANTINE_LOG


def test_happy_path_valid_json_first_try():
    """Model returns valid JSON immediately -- no repair needed."""
    good_response = json.dumps({
        "category": "billing", "urgency": "high",
        "confidence": 0.9, "reason": "Duplicate charge."
    })
    with patch("src.llm.pipeline.complete", return_value=(good_response, {"input_tokens": 50, "output_tokens": 20, "duration_ms": 300})):
        result = run_triage("I was charged twice")
        assert result.category == "billing"
        assert result.urgency == "high"


def test_model_wraps_json_in_code_fence():
    """Model adds a markdown fence around the JSON -- should still parse."""
    fenced = "```json\n" + json.dumps({
        "category": "bug", "urgency": "normal",
        "confidence": 0.7, "reason": "App crash reported."
    }) + "\n```"
    with patch("src.llm.pipeline.complete", return_value=(fenced, {"input_tokens": 40, "output_tokens": 25, "duration_ms": 250})):
        result = run_triage("The app crashes on login")
        assert result.category == "bug"


def test_repair_retry_fixes_invalid_category():
    """
    First response has an invalid category (not in the enum).
    Repair retry returns a valid one. Should succeed via repair path.
    """
    bad_first = json.dumps({
        "category": "urgent_escalation",  # not in the allowed enum
        "urgency": "high", "confidence": 0.8, "reason": "Seems urgent."
    })
    good_repair = json.dumps({
        "category": "bug", "urgency": "high",
        "confidence": 0.75, "reason": "Corrected to a valid category."
    })
    with patch("src.llm.pipeline.complete", side_effect=[
        (bad_first, {"input_tokens": 40, "output_tokens": 20, "duration_ms": 200}),
        (good_repair, {"input_tokens": 60, "output_tokens": 20, "duration_ms": 220}),
    ]):
        result = run_triage("Something is broken and urgent")
        assert result.category == "bug"  # confirms repair path was actually used


def test_both_attempts_fail_quarantines_and_raises():
    """Both the original and the repair attempt fail validation -- should quarantine and raise, never crash silently."""
    always_bad = "This is not JSON at all, sorry!"
    with patch("src.llm.pipeline.complete", side_effect=[
        (always_bad, {"input_tokens": 30, "output_tokens": 15, "duration_ms": 180}),
        (always_bad, {"input_tokens": 45, "output_tokens": 15, "duration_ms": 190}),
    ]):
        try:
            run_triage("test input for quarantine")
            assert False, "Expected TriageFailedError to be raised"
        except TriageFailedError:
            pass  # expected

    # Confirm a quarantine line was actually written
    assert QUARANTINE_LOG.exists()
    lines = QUARANTINE_LOG.read_text().strip().split("\n")
    last_entry = json.loads(lines[-1])
    assert last_entry["input"] == "test input for quarantine"
    assert "error" in last_entry


if __name__ == "__main__":
    test_happy_path_valid_json_first_try()
    print("PASS: test_happy_path_valid_json_first_try")
    test_model_wraps_json_in_code_fence()
    print("PASS: test_model_wraps_json_in_code_fence")
    test_repair_retry_fixes_invalid_category()
    print("PASS: test_repair_retry_fixes_invalid_category")
    test_both_attempts_fail_quarantines_and_raises()
    print("PASS: test_both_attempts_fail_quarantines_and_raises")
    print("\nAll pipeline tests passed.")
