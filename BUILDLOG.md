# Build Log

## Environment constraint, stated honestly upfront

This project was built in a sandboxed environment with an allowlisted
set of outbound domains that does not include `openrouter.ai`. This
shaped the whole build: I could write and fully test everything that
doesn't require an actual model response, but the real classification
quality (the actual eval score) could not be produced from here — it
needs to run once, locally, with a real key.

## What was genuinely tested, and how

- **Stage 1 (endpoint + validation + stub mode):** tested with real
  curl requests against a running server. Valid request → 200 with
  schema-shaped JSON. Missing field → 400 naming `body.text`.
  Over-length text (2500 chars) → 400 naming the same field. Zero
  model calls made in any of these, confirmed by stub mode being on.

- **Stage 3 (parse/validate/repair/quarantine):** the network call
  itself (`complete()`) was mocked, but every other line of real logic
  ran for real: JSON parsing, code-fence stripping, Pydantic schema
  validation, the repair-retry construction (including that it
  actually sends the original error back to the model), and the
  quarantine file write on double failure. Four tests, all passing —
  including one that reads back the actual `logs/quarantine.jsonl`
  file to confirm a real line was written, not just that no exception
  was thrown.

- **Stage 4 (timeout/retry/kill switch):** the kill switch was tested
  with a real curl request against a real running server with
  `LLM_ENABLED=false` — confirmed it returns the fallback immediately.
  The retry policy (never retry on 401, retry up to the limit on 429)
  was tested by mocking only the specific HTTP status code the SDK
  would raise, then counting real function calls to confirm the exact
  attempt count — 1 attempt on 401, 3 total attempts on 429. This
  proves the branching logic is correct without needing a real
  provider outage to happen on demand.

- **Stage 5 (eval harness):** the runner script itself was executed
  against a live server in stub mode. This proves the harness
  correctly calls the endpoint, compares categories, and reports a
  score — but since stub mode always answers `other`, the 3/8 result
  from that run is meaningless as a real score and is not reported as
  one anywhere in the README.

## What still needs to happen on a real machine

Stage 0 and Stage 2 need a real OpenRouter key and real network
access: getting one actual "ready" reply from the model, and running
the real prompt against real messages to see if the answers actually
look right. The eval score in the README is left as a fill-in
placeholder rather than a fabricated number, specifically so it never
gets mistaken for a real result.

## A design decision worth explaining

`temperature=0.2` rather than `0` — the assignment recommends "0 or
0.2" for this kind of classification task. I chose 0.2 over a hard 0
because a support-message classifier will see genuinely ambiguous
real-world phrasing, and a very slight amount of variance felt more
honest than forcing the model to always resolve borderline cases
identically. This is a judgment call, not a requirement — worth
revisiting once real eval data exists to see if it actually helps or
just adds noise.
