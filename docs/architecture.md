# Architecture

## Pipeline overview

```mermaid
flowchart TD
    A[("🎙️ Call recordings<br/>(mp3, mono, phone quality)")] --> B

    B["Stage 0a — Transcription<br/>Whisper, timestamped text"]
    B --> C["Stage 0b — PII anonymization<br/>regex + NER, caller → hash"]
    C --> D["Stage 1 — Taxonomy<br/>sample of calls → 8-15 categories"]
    D --> E["Stage 2 — Extraction (Batch API)<br/>per call: category + capsule<br/>+ handbook-gap flag"]
    E --> F["Stage 3 — Documents + Gap report"]
    E --> G["Stage 4 — QnA dataset"]
    F --> H["Stage 5 — Agent documents<br/>complete knowledge per category"]
    H --> I["Stage 6 — Clean KB<br/>knowledge only, RAG-ready"]

    I --> Z[("🤖 Voice-agent<br/>knowledge base")]
    F --> Y[("📋 Prioritized<br/>handbook gap report")]
    G --> Z

    P[/"📘 Company handbook<br/>(domain context in every prompt)"/] -.-> D
    P -.-> E
    P -.-> F
    P -.-> H

    style A fill:#e3f2fd,stroke:#1976d2
    style Z fill:#e8f5e9,stroke:#388e3c
    style Y fill:#fff3e0,stroke:#f57c00
    style P fill:#f3e5f5,stroke:#7b1fa2
```

## Stage-by-stage

| Stage | Script | Input → Output | Notes |
|---|---|---|---|
| 0a | `src/transcribe.py` | mp3 → timestamped `.txt` | Whisper (MLX on Apple Silicon); resumable |
| 0b | `src/anonymize.py` | transcripts → PII-free transcripts | regex (deterministic) + NER (contextual); caller number → stable hash |
| 1 | `src/stage1_taxonomy.py` | sample of transcripts → `categories.json` | human review checkpoint before continuing |
| 2 | `src/stage2_extract.py` | every transcript → `capsules.jsonl` | OpenAI **Batch API** (−50% cost), token-cap-aware sub-batching, `--finish` recovery |
| 3 | `src/stage3_documents.py` | capsules → per-category docs + `GAP-REPORT.md` | reconciles proposed new categories |
| 4 | `src/stage4_qna.py` | capsules → `qna.json` / `qna.md` | every pair tagged `handbook` vs `call` (needs verification) |
| 5 | `src/stage5_agent_docs.py` | capsules + handbook → `agent/*.md` | complete per-category knowledge, resumable |
| 6 | `src/stage6_clean_kb.py` | agent docs → `kb/*.md` | strips agent-behavior text; knowledge only, RAG-ready |

## Key design decisions

**PII is stripped before any LLM call.** Deterministic regexes handle
structured PII (phones, e-mails, national IDs, IBANs); a multilingual NER model catches names, organizations and addresses.
Caller numbers become keyed hashes, so repeat callers stay linkable. File names
are replaced, because they are sent to the LLM too.
Raw recordings and full transcripts never leave the local machine.

**NER runs on merged conversation text, not per line.** Speech-to-text splits
sentences across timestamped segments; entity recognition loses context (and
recall) on fragments. The pipeline merges segments, runs NER with full
context, then maps spans back to lines.

**The handbook rides along in every prompt.** Extraction is not generic
summarization — every stage compares what callers ask against what the
company has documented. That contrast is what produces the gap report, the
most valuable business artifact.

**Two-tier trust in every artifact.** Facts derived from the handbook are
marked certain; knowledge observed only in calls is tagged
`(needs verification)`. The voice agent states the former plainly and hedges
the latter — a cheap, effective anti-hallucination layer.

**Batch API with token-cap slicing.** Organizations have an enqueued-token
limit for batch jobs. The pipeline measures each request with `tiktoken` and
slices work into sequential sub-batches under the cap; results stream to disk
incrementally, so any interruption is resumable. A `--finish <batch_id>` mode
recovers a wedged batch and completes the remainder synchronously.

**The long stages are resumable.** Stages 0a, 0b, 2, 5 and 6 skip work whose
output already exists. Stages 1, 3 and 4 are short and start over.

## Voice-agent architecture (deployment target)

```mermaid
flowchart TD
    R["ROUTER agent<br/>triage + account mode detection"]
    R --> O["Orders &<br/>deliveries"]
    R --> I["Invoices &<br/>payments"]
    R --> N["Onboarding"]
    R --> S["Store operations<br/>& complaints"]
    R --> C["End customers"]
    R --> X["Internal /<br/>escalation"]

    O & I & N & S & C & X --> KB[("shared knowledge base<br/>output/kb/ via RAG")]

    style KB fill:#e8f5e9,stroke:#388e3c
```

Specialist agents share **one knowledge base**; they differ only in system
prompt and attached tools. See [sub-agents.md](sub-agents.md) for the full
design, and `prompts/voice_agent_system_prompt.md` for the stage-1
QnA-only agent (no tools, hallucination-resistant).

## Cost profile (real-world run, ~500 calls)

| Item | Cost |
|---|---|
| Transcription (local Whisper) | $0 (≈3h on an M1 laptop) |
| Anonymization (local NER) | $0 |
| LLM stages 1-6 (GPT-class model, Batch API for stage 2) | ≈ $5 total |

The Batch API halves the price of the highest-volume stage; prompt structure
keeps the handbook context identical across requests, which batch providers
deduplicate well.
