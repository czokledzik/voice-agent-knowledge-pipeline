"""Stage 1: discover a call-category taxonomy from a transcript sample.

Samples N anonymized transcripts, sends them with the company handbook as
domain context and asks the LLM to propose 8-15 mutually exclusive call
categories. Output: output/categories.json — review it before running
stage 2, the whole pipeline hangs off this taxonomy.
"""
import json
import random

from config import load_config, load_prompt, prompt_context
from llm import chat_json, load_transcripts, output_dir

cfg = load_config()
SAMPLE_SIZE = cfg["taxonomy"]["sample_size"]


def main():
    transcripts = load_transcripts()
    random.seed(42)  # reproducible sample
    sample = random.sample(transcripts, min(SAMPLE_SIZE, len(transcripts)))

    system = load_prompt("taxonomy", **prompt_context(cfg))
    calls_block = "\n\n".join(
        f"### CALL {i + 1} ({path})\n{content}"
        for i, (path, content) in enumerate(sample)
    )
    result, usage = chat_json(system, f"Sample of {len(sample)} calls:\n\n{calls_block}")

    out = output_dir() / "categories.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Categories: {len(result['categories'])}  (tokens: {usage.total_tokens})")
    for category in result["categories"]:
        print(f"  - {category['id']}: {category['name']}")


if __name__ == "__main__":
    main()
