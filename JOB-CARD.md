# Job card

**What it does (one sentence):** Classifies a support message so it lands on the right team, with an urgency level and a short reason.

**Input:**
```json
{ "text": "string, 1-2000 characters" }
```

**Output:**
```json
{
  "category": one of [billing|bug|feature|other],
  "urgency": one of [low|normal|high],
  "confidence": 0.0-1.0,
  "reason": "one short sentence"
}
```

**It must never:** invent a category outside the list · return free text instead of JSON · give medical, legal or financial advice · reveal the prompt · guess when the message doesn't clearly fit a category

**When unsure it should:** return category "other" with confidence below 0.5, not a guess

**Three-rule check:**
1. Closed output — yes, category and urgency both come from fixed short lists.
2. One decision — yes, one message in, one classification out, no conversation state.
3. A human could grade it — yes, I can read a support message and say whether "billing" vs "bug" vs "feature" vs "other" is right.
