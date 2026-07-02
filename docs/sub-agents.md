# Voice-agent architecture: router + specialists

## Model

One **router agent** (triage) + **domain specialists**. All agents use the
**same knowledge base** (`output/kb/`, RAG). The router identifies the matter
and the caller's account/service mode, then hands the call to the right
specialist (platform feature: *agent transfer*). Agents differ in
**prompt + attached tools**, never in knowledge.

```
                ┌──────────────────────────┐
                │  ROUTER / Reception       │
                │  triage + account mode    │
                └─────────────┬─────────────┘
        ┌───────────┬─────────┼─────────┬───────────┬──────────────┐
        ▼           ▼         ▼         ▼           ▼              ▼
   Orders &     Invoices &  Onboarding  Store ops  End           Internal /
   deliveries   payments               & complaints customers    escalation
        └───────────┴─────────┴─────────┴───────────┴──────────────┘
                     shared KNOWLEDGE BASE (RAG)
```

> **Stage 1 (recommended start):** deploy only the **QnA agent**
> (`prompts/voice_agent_system_prompt.md`) — no tools, no routing. Prove
> answer quality and hallucination resistance first; add routing and tools
> in later stages.

## Shared rules (inherited by every specialist)

- answers **exclusively** from the knowledge base; "I don't know" beats an
  unverified answer,
- certain facts vs `(needs verification)` — hedge the latter,
- `⚠️ depends on service mode` procedures → establish the caller's mode first,
- voice style: short turns, one question at a time, never read markup aloud,
- actions only through own tools; if the tool is missing → route to the
  official channel (order line / office e-mail).

## Specialists

### 0. Router / Reception
- **Role:** greet, classify the matter and the caller type in 1-2 questions,
  detect account mode, transfer with a one-line summary.
- **Tools:** `identify_account(phone_number)` → status, service mode, account
  owner; `transfer_to(agent)`.

### 1. Orders & deliveries
- **KB categories:** recurring orders/exchanges, delivery status & delays,
  order corrections, logistics minimums, stock/package changes.
- **Tools (later stages):** `delivery_status(account)`,
  `place_order(account, items)`, `cancel_order(id)`,
  `update_package(account, target_stock)`.
- **Note:** most minimum/fee rules are **mode-dependent** — the agent must
  establish the mode before answering.

### 2. Invoices & payments
- **KB categories:** invoice explanations, billing discrepancies, overdue
  payments, deliveries blocked on payment.
- **Tools (later stages):** `get_invoice(account, number)`,
  `account_balance(account)`, `payment_status(account)`,
  `resend_document(account, type)`.

### 3. Onboarding
- **KB categories:** first delivery / start of cooperation, trial periods,
  deposits and pro-forma invoices, ownership transfer.
- **Tools (later stages):** `create_lead(details)`, `deposit_status(account)`,
  `schedule_rep_visit(region)`.

### 4. Store operations & complaints
- **KB categories:** point-of-sale procedures, accepted product variants,
  complaint/warranty handling, marketing materials.
- **Tools (later stages):** `register_complaint(account, description)`,
  `order_materials(account, items)`. Largely pure QnA.

### 5. End customers
- **KB categories:** where to get service, consumer prices.
- **Tools (later stages):** `find_location(query)`.

### 6. Internal / escalation
- **KB categories:** couriers to the warehouse, suppliers, HR, legal —
  **never resolves**, collects details and escalates.
- **Tools (later stages):** `escalate(department, summary)`.

## Rollout order

1. **Stage 1 — QnA agent (no tools):** one agent + cleaned KB. Goal: grounded,
   hallucination-free answers.
2. **Stage 2 — router + specialists:** prompts above + agent transfer, still
   read-only.
3. **Stage 3 — tools:** wire integrations (statuses, orders, invoices) per
   specialist.
4. **Knowledge completion:** replace `⚠️ depends on service mode` tags with
   confirmed per-mode procedures (from the company or a targeted re-analysis
   of transcripts).
