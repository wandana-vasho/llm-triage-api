from dotenv import load_dotenv
load_dotenv()
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.routes.triage import router as triage_router

app = FastAPI(title="LLM Triage API")
app.include_router(triage_router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Return 400 (not FastAPI's default 422) naming the specific offending field,
    # so a bad request is rejected before any model call is ever made.
    errors = exc.errors()
    first = errors[0] if errors else {}
    field = ".".join(str(p) for p in first.get("loc", [])) or "unknown"
    return JSONResponse(
        status_code=400,
        content={"error": f"Invalid field: {field}", "detail": first.get("msg", "validation failed")},
    )


@app.get("/health")
def health():
    return {"status": "ok"}
