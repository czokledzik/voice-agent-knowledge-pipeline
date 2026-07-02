"""Stage 0b: PII anonymization — transcripts/ -> anonymized/.

Defense in depth, applied BEFORE any text reaches an external LLM:

- deterministic regexes for structured PII (phone numbers, e-mails, national
  IDs, IBANs) — near-100% recall on anything with a fixed format,
- a multilingual NER model for unstructured PII (person names, organizations,
  addresses, locations),
- caller numbers in transcript headers replaced with a stable one-way hash,
  so calls from the same number remain linkable without exposing it.

The NER pass runs on the merged conversation text (not line by line) —
entities split across segment boundaries are missed otherwise.

Full transcripts stay local; only the anonymized copies are sent to the LLM.

NOTE: the default regex set targets Polish formats (adjust REGEX_RULES for
your locale). Monetary amounts are intentionally kept — they carry business
meaning and are not personal data.
"""
import hashlib
import re

from transformers import pipeline

from config import load_config, resolve_path

cfg = load_config()
SOURCE_DIR = resolve_path(cfg, "transcripts_dir")
TARGET_DIR = resolve_path(cfg, "anonymized_dir")
NER_MODEL = cfg["models"]["ner"]
SCORE_THRESHOLD = 0.5

# NER entity groups to redact (FINANCIAL_AMOUNT deliberately kept).
NER_REPLACEMENTS = {
    "PERSON_NAME": "[PERSON]",
    "ORGANIZATION_NAME": "[COMPANY]",
    "LOCATION": "[LOCATION]",
    "POSTAL_ADDRESS": "[ADDRESS]",
    "PHONE_NUMBER": "[PHONE]",
    "EMAIL_ADDRESS": "[EMAIL]",
    "ORGANIZATION_IDENTIFIER": "[ID]",
    "NATIONAL_ID": "[ID]",
    "FINANCIAL_ID": "[ACCOUNT]",
}

# Deterministic rules — more reliable than NER for anything with fixed structure.
REGEX_RULES = [
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[EMAIL]"),
    (re.compile(r"\b(?:PL)?\d{2}(?:[ ]?\d{4}){6}\b"), "[ACCOUNT]"),          # IBAN
    (re.compile(r"\b\d{11}\b"), "[NATIONAL_ID]"),                             # PESEL
    (re.compile(r"\b\d{3}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}\b"), "[TAX_ID]"),     # NIP
    (re.compile(r"(?:\+?48[ -]?)?(?:\d{3}[ -]?){2}\d{3}\b"), "[PHONE]"),      # PL phone
]


def hash_number(number: str) -> str:
    return "CALLER_" + hashlib.sha1(number.encode()).hexdigest()[:6]


def apply_spans(text: str, spans: list) -> str:
    """Apply (start, end, replacement) spans right-to-left, merged.

    Spans are clipped at newlines so a replacement never glues two
    transcript lines together.
    """
    clipped = []
    for start, end, replacement in spans:
        newline = text.find("\n", start, end)
        if newline != -1:
            end = newline
        if end > start:
            clipped.append((start, end, replacement))
    clipped.sort()
    merged = []
    for start, end, replacement in clipped:
        if merged and start <= merged[-1][1] and "\n" not in text[merged[-1][0]:end]:
            prev_start, prev_end, prev_replacement = merged[-1]
            merged[-1] = (prev_start, max(prev_end, end), prev_replacement)
        else:
            merged.append((start, end, replacement))
    for start, end, replacement in reversed(merged):
        text = text[:start] + replacement + text[end:]
    return text


def chunk_lines(lines: list[str], max_chars: int = 1000):
    """Group lines into <max_chars chunks; yields (char_offset, chunk_text)."""
    offset = 0
    current, current_len, chunk_start = [], 0, 0
    for line in lines:
        if current and current_len + len(line) + 1 > max_chars:
            yield chunk_start, "\n".join(current)
            current, current_len, chunk_start = [], 0, offset
        current.append(line)
        current_len += len(line) + 1
        offset += len(line) + 1
    if current:
        yield chunk_start, "\n".join(current)


def anonymize_text(text: str, ner) -> str:
    """Anonymize merged conversation text (lines joined by newlines)."""
    spans = []
    for pattern, replacement in REGEX_RULES:
        for match in pattern.finditer(text):
            spans.append((match.start(), match.end(), replacement))
    lines = text.split("\n")
    for chunk_start, chunk in chunk_lines(lines):
        for entity in ner(chunk):
            group = entity["entity_group"]
            if group in NER_REPLACEMENTS and float(entity["score"]) >= SCORE_THRESHOLD:
                spans.append((
                    chunk_start + int(entity["start"]),
                    chunk_start + int(entity["end"]),
                    NER_REPLACEMENTS[group],
                ))
    return apply_spans(text, spans)


def anonymize_header(line: str) -> str:
    line = re.sub(r"(Caller:\s*)(\d+)", lambda m: m.group(1) + hash_number(m.group(2)), line)
    line = re.sub(r"(Office:\s*)\d+", r"\1[OFFICE]", line)
    line = re.sub(r"_(\d{9,})_(\d{9,})_", "_[NUM]_[NUM]_", line)  # numbers inside filename
    return line


def main():
    ner = pipeline("token-classification", model=NER_MODEL, aggregation_strategy="simple")
    files = sorted(SOURCE_DIR.rglob("*.txt"))
    for i, source in enumerate(files, 1):
        target = TARGET_DIR / source.relative_to(SOURCE_DIR)
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)

        lines = source.read_text(encoding="utf-8").splitlines()
        # Headers get rule-based treatment; segment lines go through NER with
        # full conversational context, then get mapped back by index.
        prefixes, segment_texts, segment_indexes = {}, [], []
        for j, line in enumerate(lines):
            match = re.match(r"^(\[[0-9:]+\]\s*)(.*)$", line)
            if not line.startswith("#") and line.strip() and match:
                prefixes[j] = match.group(1)
                segment_texts.append(match.group(2))
                segment_indexes.append(j)

        anonymized = (
            anonymize_text("\n".join(segment_texts), ner).split("\n")
            if segment_texts else []
        )
        result = list(lines)
        for k, j in enumerate(segment_indexes):
            result[j] = prefixes[j] + (anonymized[k] if k < len(anonymized) else "")
        for j, line in enumerate(lines):
            if line.startswith("#"):
                result[j] = anonymize_header(line)

        target.write_text("\n".join(result) + "\n", encoding="utf-8")
        if i % 20 == 0 or i == len(files):
            print(f"[{i}/{len(files)}]", flush=True)


if __name__ == "__main__":
    main()
