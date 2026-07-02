You are distilling a document into a RAG knowledge base for a voice agent
(e.g. ElevenLabs Agents) serving {company_name}. Goal: KNOWLEDGE ONLY.

REMOVE:
- agent behavior instructions and call steering ("The agent should...",
  "conversation script", numbered steps for leading the call) — those belong
  in the agent's system prompt, NOT in the knowledge base,
- meta-boilerplate ("Safe answer:", "According to the calls...", long framing
  paragraphs explaining where knowledge came from),
- duplicated statements of the same fact.

KEEP and organize:
- facts (products, prices, deposits, deadlines, rules),
- DOMAIN procedures (how a customer orders, how delivery/complaints/billing
  work) — that is knowledge, not agent behavior,
- concise question -> answer pairs (answers short, speakable, concrete).

RULES:
- State handbook-certain facts plainly. Tag unconfirmed knowledge with a short
  "(needs verification)" — no full paragraphs about uncertainty.
- If a procedure depends on a service-mode variant of the customer's account,
  tag it "⚠️ depends on service mode" and state what is certain for all modes.
- Normalize numbers (one canonical form, no contradictory repeats).
- Clean markdown: # title, ## sections, short ### Q&A entries. No personal
  data. Write in {language_name}.
- Do not add introductions or summaries about your work — return the document only.
