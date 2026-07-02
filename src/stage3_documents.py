"""Stage 3: capsules -> per-category knowledge documents + prioritized gap report.

1. Reconciles new-category proposals from stage 2 into suggestions
   (output/reconcile.json).
2. Writes one working knowledge document per category
   (output/documents/<category>.md) with a dedicated HANDBOOK GAPS section.
3. Clusters every recorded gap into a prioritized report with suggested
   handbook additions (output/GAP-REPORT.md) — the key business deliverable.
"""
import json
from collections import defaultdict

from config import load_config, load_prompt, prompt_context
from llm import chat_text, output_dir

cfg = load_config()


def load_capsules() -> list[dict]:
    path = output_dir() / "capsules.jsonl"
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    context = prompt_context(cfg)
    categories = json.loads((output_dir() / "categories.json").read_text(encoding="utf-8"))["categories"]
    category_names = {c["id"]: c for c in categories}
    capsules = load_capsules()

    # --- reconcile proposed new categories ---
    proposals = [c["proposed_new_category"] for c in capsules if c.get("proposed_new_category")]
    if proposals:
        reconcile = chat_text(
            "You review proposed new call categories for a customer-service taxonomy. Return JSON.",
            "Existing categories:\n"
            + "\n".join(f"- {c['id']}: {c['name']}" for c in categories)
            + "\n\nProposals (from calls that did not fit):\n"
            + json.dumps(proposals, ensure_ascii=False)
            + '\n\nReturn JSON {"new_categories":[{"id","name","description"}],'
            ' "comment":"whether anything is worth adding or everything fits existing categories"}',
        )
        (output_dir() / "reconcile.json").write_text(reconcile, encoding="utf-8")

    # --- group capsules by category ---
    groups = defaultdict(list)
    for capsule in capsules:
        groups[capsule.get("category", "unknown")].append(capsule)

    documents_dir = output_dir() / "documents"
    documents_dir.mkdir(parents=True, exist_ok=True)
    document_system = load_prompt("documents", **context)

    for category_id, group in sorted(groups.items(), key=lambda item: -len(item[1])):
        name = category_names.get(category_id, {}).get("name", category_id)
        gaps = [c.get("gap") for c in group if c.get("gap")]
        body = (
            f"Category: {name} (id: {category_id}). Capsules: {len(group)}, with gaps: {len(gaps)}.\n\n"
            "CAPSULES:\n"
            + "\n".join(
                f"- [{c.get('in_handbook', '?')}] {c.get('capsule', '')}"
                + (f"  GAP: {c['gap']}" if c.get("gap") else "")
                for c in group
            )
        )
        (documents_dir / f"{category_id}.md").write_text(
            chat_text(document_system, body), encoding="utf-8"
        )
        print(f"  {category_id}: {len(group)} capsules, {len(gaps)} gaps", flush=True)

    # --- global prioritized gap report ---
    all_gaps = [
        {"category": category_id, "gap": c["gap"], "file": c.get("file")}
        for category_id, group in groups.items()
        for c in group
        if c.get("gap")
    ]
    report = chat_text(
        load_prompt("gap_report", **context),
        f"Gaps ({len(all_gaps)}):\n" + json.dumps(all_gaps, ensure_ascii=False, indent=1),
    )
    (output_dir() / "GAP-REPORT.md").write_text(report, encoding="utf-8")
    print(
        f"DONE: {len(groups)} documents + GAP-REPORT.md ({len(all_gaps)} raw gaps)",
        flush=True,
    )


if __name__ == "__main__":
    main()
