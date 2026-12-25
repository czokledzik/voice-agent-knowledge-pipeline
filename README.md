# Voice Agent Knowledge Pipeline

**Turn hundreds of raw call recordings into a hallucination-resistant knowledge base for an AI voice agent — and a prioritized report of what your documentation is missing.**

Built for a real deployment (a service company's customer-service line, ~500 calls), then generalized: every prompt is an editable template, every company-specific value lives in one config file. Point it at your recordings and your handbook.

---

## The problem

A company wants an AI voice agent to answer customer calls. Its written documentation covers a fraction of what customers actually ask — the rest lives in the heads of the office staff. Deploying an agent on the handbook alone means either *"I don't know"* on most calls, or worse: confident hallucinations.

Meanwhile, the answers already exist — in hundreds of recorded calls nobody has time to listen to.

## What this pipeline does

```mermaid
flowchart TD
    A[("🎙️ Call recordings<br/>(mp3)")] --> B

    B["0a — Transcription<br/>Whisper, local"]
    B --> C["0b — PII anonymization<br/>regex + NER, local"]
    C --> D["1 — Taxonomy discovery<br/>8-15 call categories"]
    D --> E["2 — Per-call extraction<br/>Batch API: category + knowledge capsule<br/>+ handbook-gap detection"]
    E --> F["3 — Knowledge documents<br/>+ prioritized GAP REPORT"]
    E --> G["4 — QnA dataset<br/>verified vs needs-verification"]
    F --> H["5 — Agent documents"]
    H --> I["6 — Clean knowledge base<br/>RAG-ready, knowledge only"]

    I --> Z[("🤖 Voice-agent KB<br/>(e.g. ElevenLabs Agents)")]
    G --> Z
    F --> Y[("📋 Documentation<br/>gap report")]

    P[/"📘 Company handbook"/] -.->|domain context| D & E & F & H

    style A fill:#e3f2fd,stroke:#1976d2
    style Z fill:#e8f5e9,stroke:#388e3c
    style Y fill:#fff3e0,stroke:#f57c00
    style P fill:#f3e5f5,stroke:#7b1fa2
```

Two deliverables come out the other end:

1. **A voice-agent knowledge base** — clean markdown documents per call category, RAG-ready, with a built-in trust model (certain facts vs `(needs verification)` tags).
2. **A documentation gap report** — every question customers ask that the handbook can't answer, clustered, prioritized, with suggested handbook additions.

## Business results (real deployment, ~500 calls)

| Metric | Result |
|---|---|
| Calls processed end-to-end | **506** |
| Calls fully answerable from existing documentation | **~3%** |
| Prioritized documentation gap areas identified | **11** |
| QnA pairs extracted for the voice agent | **403** |
| Knowledge documents produced | **16** |
| Total LLM cost (Batch API, prompt reuse) | **≈ $5** |
| Human effort replaced | listening to ~30 hours of audio |

> The headline number: **only ~3% of real customer calls were fully covered by the company's existing documentation.** A voice agent deployed on that documentation alone would have failed — or hallucinated — on nearly every call. The pipeline surfaced what was missing *and* drafted the knowledge to fill it.

### Why this matters beyond one deployment

- **De-risks voice-agent projects.** You learn what the agent *can't* answer before customers do.
- **Turns call archives into an asset.** The knowledge was already paid for — every call is an expert answering a real question.
- **Improves human operations too.** The gap report is a to-do list for the company's documentation team, independent of any AI deployment.
- **Privacy by design.** Recordings and raw transcripts never leave the local machine; PII is stripped before any external API call (GDPR-friendly).

## Anti-hallucination design

The single most important property of a customer-facing agent is *not making things up*. Three mechanisms:

1. **Two-tier trust model.** Every fact is tagged at extraction time: derived from the handbook (certain) or observed only in calls (`needs verification`). The agent states the former plainly and hedges the latter.
2. **Knowledge-only KB.** Stage 6 strips agent-behavior instructions out of the knowledge base — a retrieved chunk is always an *answer*, never a stage direction. Behavior lives in the system prompt ([prompts/voice_agent_system_prompt.md](prompts/voice_agent_system_prompt.md)).
3. **Explicit refusal channel.** The system prompt makes "I don't know, let me route you to the office" a first-class answer, cheaper than any wrong one.

## Privacy: PII is stripped before the LLM

```
recordings ──► transcripts ──► ANONYMIZATION ──► anonymized transcripts ──► LLM
   local          local        regex + NER              only this leaves the machine
```

- **Deterministic regexes** for structured PII — phone numbers, e-mails, national IDs, IBANs. Numbers are found in any grouping, also across two lines. Numbers and e-mails spoken as words are not covered.
- **Multilingual NER model** for names, organizations, addresses, locations.
- **Stable keyed caller hashes** — repeat callers stay linkable without exposing numbers. The key stays in `data/.anon_key`.
- **New file names** — names are sent to the LLM too, so they are replaced. `data/anon_names.json` maps them back and stays local.
- NER runs on merged conversation text (not line fragments) — entities split across speech segments would otherwise be missed.

## Quick start

```bash
git clone https://github.com/czokledzik/voice-agent-knowledge-pipeline
cd voice-agent-knowledge-pipeline
pip install -r requirements.txt

cp .env.example .env               # add your OPENAI_API_KEY
cp config.example.yaml config.yaml # describe YOUR company + paths

# drop recordings into data/recordings/ and your handbook into data/handbook.txt

python src/transcribe.py           # 0a: speech → text (local)
python src/anonymize.py            # 0b: strip PII (local)
python src/stage1_taxonomy.py      # 1: discover categories — REVIEW output/categories.json!
python src/stage2_extract.py       # 2: extract knowledge from every call (Batch API)
python src/stage3_documents.py     # 3: documents + GAP-REPORT.md
python src/stage4_qna.py           # 4: QnA dataset
python src/stage5_agent_docs.py    # 5: complete agent documents
python src/stage6_clean_kb.py      # 6: clean RAG-ready KB → output/kb/
```

Upload `output/kb/*.md` to your voice-agent platform as the knowledge base and use [prompts/voice_agent_system_prompt.md](prompts/voice_agent_system_prompt.md) as the system prompt.

**The long stages (0a, 0b, 2, 5, 6) are resumable** — re-running skips completed work. Stages 1, 3 and 4 start over and overwrite their output. If a batch job wedges on a straggler, cancel it and run: `python src/stage2_extract.py --finish <batch_id>`.

## Adapting to your company

No code changes needed:

- **`config.yaml`** — company name, one-paragraph domain description, language, models, paths.
- **`prompts/*.md`** — every prompt is a plain markdown file with `{placeholders}`; edit freely.

The pipeline is domain-agnostic: it has been run on a service company's order/billing/complaints line, and the same structure applies to any call-heavy customer-service operation.

## Repository layout

```
src/            pipeline stages (0a → 6), config loader, LLM helpers
prompts/        editable prompt templates + voice-agent system prompt
docs/           architecture deep-dive, sub-agent design
examples/       synthetic sample: transcript → capsule → KB doc → QnA
```

- [docs/architecture.md](docs/architecture.md) — stage-by-stage design, key decisions, cost profile
- [docs/sub-agents.md](docs/sub-agents.md) — target multi-agent architecture (router + specialists, shared KB)
- [examples/](examples/) — what each stage's output looks like (synthetic data)

## Tech stack

Python · OpenAI API (chat + **Batch API**, −50% cost) · Whisper (local, MLX) · Hugging Face Transformers (NER) · tiktoken (token-cap-aware batch slicing)

## Limitations & honest notes

- NER recall on organization names is imperfect when speech-to-text mangles them — structured PII (phones, IDs) is caught deterministically, but an unusual shop name may slip through. Review before publishing anonymized data externally.
- The taxonomy (stage 1) is a human review checkpoint by design — 5 minutes of review there saves hours downstream.
- Knowledge extracted only from calls is *drafted*, not *trusted* — the `needs verification` workflow exists precisely so a human confirms it before the agent states it as fact.

## Tests

`python -m unittest discover tests` — covers the anonymizer, with no model download.

## License

MIT
