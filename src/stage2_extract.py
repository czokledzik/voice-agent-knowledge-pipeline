"""Stage 2: per-call extraction — category + knowledge capsule + handbook-gap flag.

For every anonymized transcript the LLM returns:
  category, confidence, optional new-category proposal, a 2-5 sentence
  knowledge capsule, an in_handbook verdict (yes/partially/no/n-a) and —
  the key output — a description of what the handbook is missing.

Runs through the OpenAI Batch API (50% cheaper). The org-level enqueued-token
cap is respected by slicing requests into sequential sub-batches (sized with
tiktoken). Results are written incrementally, so the job is resumable.

If a batch wedges on a straggler, cancel it and run with --finish <batch_id>:
completed results are collected and the remainder is processed synchronously.
"""
import io
import json
import sys
import time

import tiktoken

from config import load_config, load_prompt, prompt_context
from llm import chat_json, client, load_transcripts, output_dir

cfg = load_config()
MODEL = cfg["models"]["llm"]
MAX_COMPLETION_TOKENS = cfg["batch"]["max_completion_tokens"]
TOKEN_CAP = cfg["batch"]["enqueued_token_cap"]
ENCODING = tiktoken.get_encoding("o200k_base")

RESULTS_FILE = output_dir() / "capsules.jsonl"
MAP_FILE = output_dir() / "_request_map.json"


def build_system_prompt() -> str:
    categories = json.loads((output_dir() / "categories.json").read_text(encoding="utf-8"))
    category_list = "\n".join(
        f"- {c['id']}: {c['name']} — {c['description']}" for c in categories["categories"]
    )
    return load_prompt("extract", categories=category_list, **prompt_context(cfg))


def build_requests(system: str):
    requests, request_map = [], {}
    for i, (path, content) in enumerate(load_transcripts()):
        custom_id = f"req-{i:04d}"
        request_map[custom_id] = path
        token_cost = (
            len(ENCODING.encode(system)) + len(ENCODING.encode(content))
            + 64 + MAX_COMPLETION_TOKENS
        )
        requests.append((token_cost, {
            "custom_id": custom_id,
            "method": "POST",
            "url": "/v1/chat/completions",
            "body": {
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": f"CALL ({path}):\n{content}"},
                ],
                "max_completion_tokens": MAX_COMPLETION_TOKENS,
                "response_format": {"type": "json_object"},
            },
        }))
    return requests, request_map


def slice_into_sub_batches(requests):
    """Pack requests into sub-batches under the enqueued-token cap."""
    current, accumulated = [], 0
    for token_cost, request in requests:
        if current and accumulated + token_cost > TOKEN_CAP:
            yield current
            current, accumulated = [], 0
        current.append(request)
        accumulated += token_cost
    if current:
        yield current


def run_batch(requests) -> str:
    payload = "\n".join(json.dumps(r, ensure_ascii=False) for r in requests).encode()
    uploaded = client.files.create(file=io.BytesIO(payload), purpose="batch")
    batch = client.batches.create(
        input_file_id=uploaded.id,
        endpoint="/v1/chat/completions",
        completion_window="24h",
    )
    print(f"  batch {batch.id} ({len(requests)} requests)", flush=True)
    while True:
        state = client.batches.retrieve(batch.id)
        if state.status in ("completed", "failed", "expired", "cancelled"):
            break
        time.sleep(30)
    if state.status != "completed":
        raise RuntimeError(f"batch {state.status}: {state.errors}")
    return client.files.content(state.output_file_id).text


def parse_result_line(line: str, request_map: dict) -> dict:
    envelope = json.loads(line)
    try:
        result = json.loads(envelope["response"]["body"]["choices"][0]["message"]["content"])
    except Exception:
        result = {"category": "unparseable", "_error": True}
    result["file"] = request_map[envelope["custom_id"]]
    return result


def save(rows):
    RESULTS_FILE.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8"
    )


def load_existing() -> list[dict]:
    if RESULTS_FILE.exists():
        return [json.loads(l) for l in RESULTS_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    return []


def finish(stuck_batch_id: str):
    """Recovery: collect a cancelled batch's completed results, then process
    whatever is still missing with synchronous calls."""
    state = client.batches.retrieve(stuck_batch_id)
    if state.status in ("validating", "in_progress", "finalizing", "cancelling"):
        raise SystemExit(f"batch is still {state.status}: wait or cancel it first, or you pay twice")

    system = build_system_prompt()
    request_map = json.loads(MAP_FILE.read_text(encoding="utf-8"))
    rows = load_existing()
    done = {r["file"] for r in rows}

    if state.output_file_id:
        for line in client.files.content(state.output_file_id).text.splitlines():
            result = parse_result_line(line, request_map)
            if result["file"] not in done and not result.get("_error"):
                rows.append(result)
                done.add(result["file"])
    save(rows)
    print(f"after batch recovery: {len(rows)} capsules", flush=True)

    missing = [(p, c) for p, c in load_transcripts() if p not in done]
    print(f"missing: {len(missing)} -> processing synchronously", flush=True)
    for i, (path, content) in enumerate(missing, 1):
        try:
            result, _ = chat_json(system, f"CALL ({path}):\n{content}")
        except Exception as exc:
            result = {"category": "unparseable", "_error": str(exc)}
        result["file"] = path
        rows.append(result)
        if i % 10 == 0 or i == len(missing):
            save(rows)
            print(f"  {i}/{len(missing)}", flush=True)
    save(rows)
    print(f"DONE: {len(rows)} capsules", flush=True)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--finish":
        finish(sys.argv[2])
        return

    system = build_system_prompt()
    requests, request_map = build_requests(system)
    MAP_FILE.write_text(json.dumps(request_map, ensure_ascii=False), encoding="utf-8")

    sub_batches = list(slice_into_sub_batches(requests))
    print(f"Requests: {len(requests)} | sub-batches: {len(sub_batches)}", flush=True)

    rows = load_existing()
    done = {r["file"] for r in rows}
    for n, sub_batch in enumerate(sub_batches, 1):
        pending = [r for r in sub_batch if request_map[r["custom_id"]] not in done]
        if not pending:
            print(f"Sub-batch {n}/{len(sub_batches)}: already done, skipping", flush=True)
            continue
        print(f"Sub-batch {n}/{len(sub_batches)}", flush=True)
        for line in run_batch(pending).splitlines():
            rows.append(parse_result_line(line, request_map))
        save(rows)
        print(f"  saved {len(rows)} capsules total", flush=True)

    print(f"DONE: {len(rows)} capsules -> {RESULTS_FILE}", flush=True)


if __name__ == "__main__":
    main()
