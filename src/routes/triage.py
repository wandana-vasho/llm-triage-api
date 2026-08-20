import os
from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from src.llm.schema import TriageInput, TriageOutput
from src.llm.pipeline import run_triage, TriageFailedError
from src.llm.provider import LLMDisabledError, LLMTimeoutError

router = APIRouter()


@router.post("/triage", response_model=TriageOutput)
def triage(payload: TriageInput):
    # Stub mode: skip the model entirely, return a fixed schema-valid response.
    # Lets the whole endpoint be built/tested without spending a single real call.
    if os.environ.get("LLM_STUB") == "1":
        return TriageOutput(
            category="other",
            urgency="low",
            confidence=0.42,
            reason="Stub mode response — no model was called.",
        )

    try:
        return run_triage(payload.text)
    except LLMDisabledError:
        # Kill switch: deterministic fallback instead of a hard failure.
        return TriageOutput(
            category="other",
            urgency="low",
            confidence=0.0,
            reason="LLM disabled via kill switch — fallback response, not a real classification.",
        )
    except LLMTimeoutError:
        raise HTTPException(status_code=504, detail="Model call timed out.")
    except TriageFailedError as e:
        raise HTTPException(status_code=422, detail=str(e))
