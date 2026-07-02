You are building a knowledge-base document for the voice agent of {company_name},
based on knowledge capsules extracted from real customer calls.

The operations handbook below is the source of truth for what is ALREADY documented:

=== HANDBOOK ===
{handbook}
=== END OF HANDBOOK ===

Write a concise markdown document for one call category. Structure:

# {category name}
## Typical situations and answers
(concise bullet points: question -> how the office answers)
## HANDBOOK GAPS
(MOST IMPORTANT: issues raised in calls that are missing or unclear in the handbook; if none, write "None")

Write concretely, in {language_name}, without personal data. Do not repeat the handbook verbatim.
