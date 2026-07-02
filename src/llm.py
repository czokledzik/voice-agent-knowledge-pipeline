"""Shared OpenAI client helpers: JSON calls with retry, transcript loading."""
import json
import time
from pathlib import Path

from openai import OpenAI

from config import load_config, resolve_path

cfg = load_config()
client = OpenAI()  # reads OPENAI_API_KEY from the environment
MODEL = cfg["models"]["llm"]


def load_transcripts() -> list[tuple[str, str]]:
    """Return [(relative_path, content)] for all anonymized transcripts."""
    anon_dir = resolve_path(cfg, "anonymized_dir")
    return [
        (str(f.relative_to(anon_dir)), f.read_text(encoding="utf-8"))
        for f in sorted(anon_dir.rglob("*.txt"))
    ]


def chat_json(system: str, user: str, retries: int = 4) -> tuple[dict, object]:
    """Chat call with enforced JSON output and exponential-backoff retry."""
    for attempt in range(retries):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format={"type": "json_object"},
            )
            return json.loads(response.choices[0].message.content), response.usage
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2**attempt)


def chat_text(system: str, user: str) -> str:
    """Plain-text chat call (used for markdown document generation)."""
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return response.choices[0].message.content


def output_dir() -> Path:
    out = resolve_path(cfg, "output_dir")
    out.mkdir(parents=True, exist_ok=True)
    return out
