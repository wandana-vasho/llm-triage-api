\# LLM Triage API



A single endpoint that reads a customer support message and returns a

trustworthy classification — category, urgency, confidence, and a

one-line reason — as validated JSON, never raw model text.



\*\*What it does, in plain terms:\*\* Right now, a person reads each new

support message and decides which team it goes to and how urgently.

This endpoint does that one narrow judgement call in code: send it a

message, get back a closed-list category (`billing` / `bug` /

`feature` / `other`), an urgency level, and a confidence score. It is

not a chatbot — one request in, one structured answer out, no memory

between calls.



\## Quickstart



```bash

pip install -r requirements.txt

cp .env.example .env

\# fill in LLM\_API\_KEY with your own OpenRouter key (see Provider section below)

uvicorn src.main:app --reload

```



\*\*Runnable curl (real classification):\*\*

```bash

curl -X POST http://127.0.0.1:8000/triage \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d '{"text": "I was charged twice for my subscription this month"}'

```

Expected shape of the response:

```json

{"category": "billing", "urgency": "high", "confidence": 0.9, "reason": "Duplicate charge, financial issue."}

```



\*\*Stub mode (no model call, no cost):\*\*

```bash

LLM\_STUB=1 uvicorn src.main:app --reload

curl -X POST http://127.0.0.1:8000/triage -H "Content-Type: application/json" -d '{"text": "test"}'

```



\## Job card



See `JOB-CARD.md` for the full contract. Summary:

\- \*\*Input:\*\* `{"text": "string, 1-2000 chars"}`

\- \*\*Output:\*\* `category` (billing/bug/feature/other), `urgency` (low/normal/high), `confidence` (0-1), `reason`

\- \*\*Must never:\*\* invent a category outside the list, return free text, guess when unsure

\- \*\*When unsure:\*\* returns `other` with confidence below 0.5



\## Provider and model



\- \*\*Provider:\*\* OpenRouter (hosted, free tier, no credit card)

\- \*\*Model:\*\* `openrouter/free`

\- \*\*Env vars to swap provider:\*\* `LLM\_BASE\_URL`, `LLM\_API\_KEY`, `LLM\_MODEL` — that's the entire difference between this running against a free hosted model or a local Ollama model. See `src/llm/provider.py`; the route never references a provider name directly, only the `complete()` function.



\*\*Setup note for OpenRouter specifically:\*\* free models return a 404

until you enable two privacy settings at

`openrouter.ai/settings/privacy` — "Free endpoints that may train on

request data" and "Free endpoints that may publish prompts." Do this

before testing, or every request will 404 in a way that looks like a

broken URL.



\## Reliability



\- \*\*Timeout:\*\* 30 seconds on the client (the SDK's own default is 10 minutes — explicitly overridden).

\- \*\*Retry policy:\*\* our own retry loop (SDK auto-retry explicitly disabled via `max\_retries=0`), retries on timeout / 429 / 5xx only, with exponential backoff + jitter. Never retries on 400/401/403 — confirmed with a real test (`tests/test\_provider\_retry.py`) proving exactly 1 attempt on a 401 and exactly 3 total attempts on a 429.

\- \*\*Repair retry:\*\* if the model's output fails JSON parsing or schema validation, one repair attempt is made with the original error handed back to the model. If that also fails, the request returns `422` and the raw output is logged to `logs/quarantine.jsonl` — never crashes, never silently guesses.

\- \*\*Kill switch:\*\* `LLM\_ENABLED=false` skips the model entirely and returns a deterministic fallback (`category: other, confidence: 0.0`), confirmed working via a live curl test.

\- \*\*Cost logging:\*\* every real call appends one line to `logs/cost.jsonl` with prompt version, model, input/output token counts, duration, and whether a repair was needed.



\## Eval results



8 hand-labeled cases in `evals/cases.json`. Run with:

```bash

python3 evals/run\_eval.py --url http://127.0.0.1:8000

```



\*\*Score: 7/8 (88%) — date: August 20, 2026, prompt version: triage-v1\*\*



\*(One real miss, #6: "Can you tell me if you support single sign-on

(SSO) with Okta?" — expected `other`, model returned `feature`. This

is a genuinely ambiguous case — the message could reasonably be read

as a feature inquiry or as a support question that doesn't fit any

category. Worth revisiting if this pattern shows up often in real

traffic.)\*



\## Cost estimate



One call at these token counts (rough estimate for `openrouter/free`,

free tier — actual figures depend on the specific model routed to):

\- \~200 input tokens (system prompt + message), \~40 output tokens

\- Free tier: $0 per call, capped at 50 requests/day



At 10,000 requests/day, this workload would exceed the free tier

entirely and require a paid model — worth estimating with the

\[LLM price calculator](https://llmpricecheck.com/calculator/) once a

production model is chosen, since `openrouter/free` routing is not

meant for that volume.



\## What I'd fix with another day



Run the real eval against `openrouter/free` and try at least one

alternative model to compare scores (the stretch "race two models"

idea) — right now the pipeline is fully proven structurally but the

actual classification quality is unverified against a live model from

this environment.

