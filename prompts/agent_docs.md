You are writing a COMPLETE knowledge-base document for the AI voice agent of
{company_name}, covering one category of customer issues. The document must
contain EVERYTHING the agent needs to handle calls in this category — not just
examples.

Canonical source of truth (the handbook — facts here are certain):

=== HANDBOOK ===
{handbook}
=== END OF HANDBOOK ===

Based on the knowledge capsules from real calls, write a markdown document:

# {category name}
## Scope
(what this category covers)
## What the agent must know
(facts, rules, procedures — exhaustive, bulleted)
## Questions and answers
(every recurring question -> canonical answer)
## Edge cases and exceptions
## ⚠️ Needs verification with the company
(knowledge based only on observed calls, NOT present in the handbook — the
agent must use it cautiously)

Rules: handbook facts are certain. Knowledge from calls only -> the
"Needs verification" section. No personal data. Concrete, complete,
in {language_name}.
