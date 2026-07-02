"""Stage 5: complete knowledge documents for the voice agent.

Produces output/agent/:
  - 00-general-handbook.md   canonical facts restructured from the handbook,
  - <category>.md            everything the agent needs per category
                             (scope, facts, Q&A, edge cases, and a separate
                             "needs verification" section for call-derived
                             knowledge),
  - zz-other.md              calls that fit no category (new-category proposals).

Resumable — existing files are skipped, so an interrupted run (e.g. API quota)
can simply be re-run.
"""
import json
from collections import defaultdict

from config import load_config, load_prompt, prompt_context
from llm import chat_text, output_dir

cfg = load_config()
SKIP_CATEGORIES = {"unparseable"}


def is_uncategorized(capsule: dict) -> bool:
    return bool(capsule.get("proposed_new_category"))


def main():
    context = prompt_context(cfg)
    agent_dir = output_dir() / "agent"
    agent_dir.mkdir(parents=True, exist_ok=True)

    categories = json.loads((output_dir() / "categories.json").read_text(encoding="utf-8"))["categories"]
    category_names = {c["id"]: c for c in categories}
    capsules = [
        json.loads(l)
        for l in (output_dir() / "capsules.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]

    # 1) canonical general document from the handbook
    general = agent_dir / "00-general-handbook.md"
    if general.exists():
        print("general: skipping (done)", flush=True)
    else:
        print("general (handbook)...", flush=True)
        general.write_text(
            chat_text(load_prompt("general_document", **context), context["handbook"]),
            encoding="utf-8",
        )

    # 2) group capsules; uncategorized ones go to the "other" bucket
    groups = defaultdict(list)
    other = []
    for capsule in capsules:
        if is_uncategorized(capsule):
            other.append(capsule)
        elif capsule.get("category") not in SKIP_CATEGORIES:
            groups[capsule.get("category", "unknown")].append(capsule)

    document_system = load_prompt("agent_docs", **context)

    def capsule_lines(group):
        return "\n".join(
            f"- [{c.get('in_handbook', '?')}] {c.get('capsule', '')}"
            + (f"  GAP: {c['gap']}" if c.get("gap") else "")
            for c in group
        )

    for category_id, group in sorted(groups.items(), key=lambda item: -len(item[1])):
        target = agent_dir / f"{category_id}.md"
        if target.exists():
            print(f"  {category_id}: skipping (done)", flush=True)
            continue
        name = category_names.get(category_id, {}).get("name", category_id)
        body = f"Category: {name}\nCapsules: {len(group)}\n\n{capsule_lines(group)}"
        target.write_text(chat_text(document_system, body), encoding="utf-8")
        print(f"  {category_id}: {len(group)}", flush=True)

    # 3) uncategorized bucket
    if other and not (agent_dir / "zz-other.md").exists():
        body = "Calls with no matching category (model proposed new ones):\n\n" + "\n".join(
            f"- proposal: {c['proposed_new_category'].get('name')} | "
            f"[{c.get('in_handbook', '?')}] {c.get('capsule', '')}"
            + (f"  GAP: {c['gap']}" if c.get("gap") else "")
            for c in other
        )
        extra = "\nNOTE: this is a mixed bag of topics that fit no category. Group them by sub-topic."
        (agent_dir / "zz-other.md").write_text(
            chat_text(document_system + extra, body), encoding="utf-8"
        )
        print(f"  other: {len(other)}", flush=True)

    print(f"DONE: {len(list(agent_dir.glob('*.md')))} documents in {agent_dir}", flush=True)


if __name__ == "__main__":
    main()
