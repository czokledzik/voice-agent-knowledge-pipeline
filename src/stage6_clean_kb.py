"""Stage 6: distill agent documents into a clean, RAG-ready knowledge base.

Voice-agent platforms (e.g. ElevenLabs) retrieve chunks from the knowledge
base — the KB must contain KNOWLEDGE ONLY. This stage:
  - removes agent behavior instructions (those belong in the system prompt,
    not the KB, where a retrieved "how to steer the call" chunk could crowd
    out the actual answer),
  - strips meta-boilerplate and duplicate facts,
  - keeps a compact "(needs verification)" tag on call-derived knowledge,
  - flags procedures that depend on a service-mode variant the transcripts
    did not disambiguate.

Input: output/agent/*.md  ->  Output: output/kb/*.md
Resumable; pass a filename fragment as an argument to re-run a single file.
"""
import sys

from config import load_config, load_prompt, prompt_context
from llm import chat_text, output_dir

cfg = load_config()


def main():
    source_dir = output_dir() / "agent"
    target_dir = output_dir() / "kb"
    target_dir.mkdir(parents=True, exist_ok=True)

    system = load_prompt("clean_kb", **prompt_context(cfg))
    only = sys.argv[1] if len(sys.argv) > 1 else None

    for source in sorted(source_dir.glob("*.md")):
        if only and only not in source.name:
            continue
        target = target_dir / source.name
        if target.exists() and not only:
            print(f"  {source.name}: skipping (done)", flush=True)
            continue
        target.write_text(
            chat_text(system, source.read_text(encoding="utf-8")), encoding="utf-8"
        )
        print(f"  cleaned {source.name}", flush=True)

    print("DONE", flush=True)


if __name__ == "__main__":
    main()
