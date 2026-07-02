"""Stage 4: capsules -> QnA dataset (customer question -> canonical answer).

Each pair is tagged with its source: "handbook" (safe to serve) or "call"
(based on observed office practice only — flagged needs_verification, to be
confirmed with the company before the voice agent may state it as fact).

Outputs: output/qna.json (structured) and output/qna.md (human review copy).
"""
import json
from collections import defaultdict

from config import load_config, load_prompt, prompt_context
from llm import chat_json, output_dir

cfg = load_config()
SKIP_CATEGORIES = {"unparseable"}  # add technical categories (e.g. failed calls) here


def main():
    context = prompt_context(cfg)
    categories = json.loads((output_dir() / "categories.json").read_text(encoding="utf-8"))["categories"]
    category_names = {c["id"]: c for c in categories}
    capsules = [
        json.loads(l)
        for l in (output_dir() / "capsules.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]

    groups = defaultdict(list)
    for capsule in capsules:
        groups[capsule.get("category", "unknown")].append(capsule)

    system = load_prompt("qna", **context)
    all_pairs, markdown = [], [f"# {cfg['company']['name']} — QnA knowledge base\n"]

    for category_id, group in sorted(groups.items(), key=lambda item: -len(item[1])):
        if category_id in SKIP_CATEGORIES:
            continue
        name = category_names.get(category_id, {}).get("name", category_id)
        body = (
            f"Category: {name}\n\nCAPSULES:\n"
            + "\n".join(
                f"- [{c.get('in_handbook', '?')}] {c.get('capsule', '')}"
                + (f" GAP: {c['gap']}" if c.get("gap") else "")
                for c in group
            )
        )
        try:
            result, _ = chat_json(system, body)
        except Exception as exc:
            print(f"  ERROR {category_id}: {exc}", flush=True)
            continue
        pairs = result.get("qna", [])
        for pair in pairs:
            pair["category"] = category_id
            all_pairs.append(pair)
        markdown.append(f"\n## {name}\n")
        for pair in pairs:
            tag = (
                "verified (handbook)"
                if pair.get("source") == "handbook"
                else "⚠️ needs verification (from calls)"
            )
            markdown.append(
                f"**Q: {pair.get('question', '')}**  \nA: {pair.get('answer', '')}  \n_{tag}_\n"
            )
        print(f"  {category_id}: {len(pairs)} QnA pairs", flush=True)

    (output_dir() / "qna.json").write_text(
        json.dumps(all_pairs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir() / "qna.md").write_text("\n".join(markdown), encoding="utf-8")
    needs_verification = sum(1 for p in all_pairs if p.get("needs_verification"))
    print(
        f"DONE: {len(all_pairs)} QnA pairs -> qna.json/qna.md ({needs_verification} need verification)",
        flush=True,
    )


if __name__ == "__main__":
    main()
