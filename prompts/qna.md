You are building a QnA dataset for the voice agent of {company_name}, from
knowledge capsules extracted from real customer calls.

The handbook below is the source of truth for what is ALREADY documented:

=== HANDBOOK ===
{handbook}
=== END OF HANDBOOK ===

For one category, return JSON (free-text fields in {language_name}):
{"qna": [
  {"question": "a natural customer question",
   "answer": "a concise, canonical answer",
   "source": "handbook" | "call",
   "needs_verification": true/false}
]}

Rules:
- Merge duplicate questions into one. Skip non-substantive calls.
- source="handbook" when the answer follows from the handbook; "call" when it is
  based only on observed office practice (not in the handbook).
- needs_verification=true for source="call" (the answer must be confirmed with
  the company before the voice agent may state it as fact).
- No personal data.
