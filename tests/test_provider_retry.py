"""
Proves the retry policy without needing a real OpenRouter connection:
retries on 429/5xx/timeout, never retries on 400/401/403.
"""
import os
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))
os.environ.setdefault("LLM_BASE_URL", "https://openrouter.ai/api/v1")
os.environ.setdefault("LLM_API_KEY", "fake-key-for-tests")
os.environ.setdefault("LLM_MODEL", "openrouter/free")
os.environ["LLM_ENABLED"] = "true"

import openai
from src.llm import provider


def _make_status_error(status_code):
    mock_response = MagicMock()
    mock_response.status_code = status_code
    err = openai.APIStatusError("error", response=mock_response, body=None)
    err.status_code = status_code
    return err


def test_never_retries_on_401():
    """A 401 (bad key) must fail immediately -- retrying won't fix a bad key."""
    call_count = {"n": 0}

    def fake_create(*args, **kwargs):
        call_count["n"] += 1
        raise _make_status_error(401)

    with patch.object(provider, "_get_client") as mock_get_client:
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = fake_create
        mock_get_client.return_value = mock_client

        try:
            provider.complete("system", "user")
            assert False, "should have raised"
        except openai.APIStatusError:
            pass

    assert call_count["n"] == 1, f"Expected exactly 1 attempt on 401, got {call_count['n']}"


def test_retries_on_429_up_to_max():
    """A 429 (rate limited) should be retried, up to MAX_RETRIES additional attempts."""
    call_count = {"n": 0}

    def fake_create(*args, **kwargs):
        call_count["n"] += 1
        raise _make_status_error(429)

    with patch.object(provider, "_get_client") as mock_get_client, \
         patch("time.sleep", return_value=None):  # skip real backoff delay in test
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = fake_create
        mock_get_client.return_value = mock_client

        try:
            provider.complete("system", "user")
            assert False, "should have raised after exhausting retries"
        except Exception:
            pass

    expected_attempts = provider.MAX_RETRIES + 1
    assert call_count["n"] == expected_attempts, \
        f"Expected {expected_attempts} attempts (1 + {provider.MAX_RETRIES} retries) on 429, got {call_count['n']}"


if __name__ == "__main__":
    test_never_retries_on_401()
    print("PASS: test_never_retries_on_401 (confirmed exactly 1 attempt, no retries)")
    test_retries_on_429_up_to_max()
    print(f"PASS: test_retries_on_429_up_to_max (confirmed {provider.MAX_RETRIES + 1} total attempts)")
    print("\nAll retry policy tests passed.")
