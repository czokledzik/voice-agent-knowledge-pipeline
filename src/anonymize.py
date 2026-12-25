"""Stage 0b: PII anonymization — transcripts/ -> anonymized/.

Defense in depth, applied BEFORE any text reaches an external LLM:

- deterministic regexes for structured PII (phone numbers, e-mails, national
  IDs, IBANs), but not for numbers spoken as words,
- a multilingual NER model for unstructured PII (person names, organizations,
  addresses, locations),
- caller numbers replaced with a keyed hash (the key stays in data/.anon_key),
  so calls from the same number remain linkable without exposing it,
- file and folder names replaced completely: they are sent to the LLM too, and
  can contain anything. data/anon_names.json maps them back to the recordings.

The NER pass runs on the merged conversation text (not line by line) —
entities split across segment boundaries are missed otherwise. A match that
spans two lines is redacted on both.

Full transcripts stay local; only the anonymized copies are sent to the LLM.

NOTE: the default regex set targets Polish formats (adjust REGEX_RULES for
your locale). Monetary amounts are intentionally kept — they carry business
meaning and are not personal data.
"""
import hashlib
import hmac
import json
import re
import secrets
from pathlib import Path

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

# Speech-to-text writes the same number as "601 202 303", "601, 202, 303" or on two
# lines, so up to 3 separators may stand between any two digits.
SEP = r"[ \n.,()/-]{0,3}"
NOT_MONEY = r"(?!\d)(?!\s?(?:(?:zł|złot\w+|zl|PLN|EUR|USD)\b|€|\$))"


def digits(count: int) -> str:
    return rf"(?<!\d)\d(?:{SEP}\d){{{count - 1}}}{NOT_MONEY}"


# Deterministic rules. Deliberately greedy: a 9-digit order number is redacted as well.
REGEX_RULES = [
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[EMAIL]"),
    (re.compile(rf"(?:PL ?)?(?<!\d)\d{{2}}(?:{SEP}\d{{4}}){{6}}(?!\d)"), "[ACCOUNT]"),  # IBAN
    (re.compile(digits(11)), "[NATIONAL_ID]"),                                         # PESEL
    (re.compile(digits(10)), "[TAX_ID]"),                                              # NIP
    (re.compile(rf"(?:(?:\+|\b00)48{SEP})" + digits(9).replace(r"(?<!\d)", "")), "[PHONE]"),
    (re.compile(digits(9)), "[PHONE]"),
    (re.compile(r"\d{12,}"), "[NUMBER]"),                                              # e.g. foreign phone
]


def load_key() -> bytes:
    """Local secret for hashing. Without it, phone numbers could be brute-forced."""
    path = SOURCE_DIR.parent / ".anon_key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip().encode()


def hash_number(number: str, label: str = "CALLER") -> str:
    return f"{label}_" + hmac.new(load_key(), number.encode(), hashlib.sha256).hexdigest()[:10]


def anonymous_name(relative: Path) -> str:
    """New file name: date, time and caller hash if the name follows the convention,
    plus a hash of the full path, so two recordings never share a name."""
    call = re.match(r"(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})_(\d+)_\d+_", relative.name)
    prefix = f"{call.group(1)}_{hash_number(call.group(2))}_" if call else ""
    return prefix + hash_number(str(relative), "REC") + ".txt"


def apply_spans(text: str, spans: list) -> str:
    """Apply (start, end, replacement) spans right-to-left, merged.

    A span crossing a newline is split into one piece per line, so every part
    is redacted and two transcript lines are never glued together.
    """
    clipped = []
    for start, end, replacement in spans:
        for part in re.finditer(r"[^\n]+", text[start:end]):
            clipped.append((start + part.start(), start + part.end(), replacement))
    clipped.sort(key=lambda span: (span[0], -span[1]))  # longest match names the span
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


def anonymize_header(line: str, name: str) -> str:
    """Keep only known header lines; anything else came from the file name."""
    if re.fullmatch(r"# Call [\d-]+ [\d:]+", line):
        return line
    caller = re.fullmatch(r"# Caller: (\d+)  \|  Office: \d+", line)
    if caller:
        return f"# Caller: {hash_number(caller.group(1))}  |  Office: [OFFICE]"
    return f"# File: {name}"


def main():
    ner = pipeline("token-classification", model=NER_MODEL, aggregation_strategy="simple")
    files = sorted(SOURCE_DIR.rglob("*.txt"))
    names = {source: anonymous_name(source.relative_to(SOURCE_DIR)) for source in files}
    unknown = {str(f.relative_to(TARGET_DIR)) for f in TARGET_DIR.rglob("*.txt")} - set(names.values())
    if unknown:  # e.g. made by an older version, with phone numbers in the names
        raise SystemExit(
            f"{len(unknown)} files in {TARGET_DIR} match no transcript and would be sent to the LLM. "
            "Remove that folder and output/, then run again."
        )
    (SOURCE_DIR.parent / "anon_names.json").write_text(
        json.dumps({name: str(source.relative_to(SOURCE_DIR)) for source, name in names.items()},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    for i, source in enumerate(files, 1):
        target = TARGET_DIR / names[source]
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
                result[j] = anonymize_header(line, names[source])

        target.write_text("\n".join(result) + "\n", encoding="utf-8")
        if i % 20 == 0 or i == len(files):
            print(f"[{i}/{len(files)}]", flush=True)


if __name__ == "__main__":
    main()
