"""Anonymizer tests. The NER model and config are replaced with small fakes, so nothing is downloaded."""
import re
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
WORK = Path(tempfile.mkdtemp())


def fake_ner(text):
    return [
        {"entity_group": "PERSON_NAME", "score": 0.99, "start": m.start(), "end": m.end()}
        for m in re.finditer(r"Jan\s+Kowalski", text)
    ]


sys.modules["transformers"] = types.SimpleNamespace(pipeline=lambda *a, **k: fake_ner)
sys.modules["config"] = types.SimpleNamespace(
    load_config=lambda: {"models": {"ner": "fake"}},
    resolve_path=lambda cfg, key: WORK / key,
)
import anonymize  # noqa: E402


class AnonymizeText(unittest.TestCase):
    def check(self, text, expected):
        self.assertEqual(anonymize.anonymize_text(text, fake_ner), expected)

    def test_phone_in_any_grouping(self):
        for phone in ["601202303", "601 202 303", "601-202-303", "22 123 45 67", "601 20 23 03", "+48 601 202 303",
                      "0048601202303", "601, 202, 303", "601.202.303", "601 - 202 - 303"]:
            self.check(f"call {phone} please", "call [PHONE] please")

    def test_number_before_a_word_that_looks_like_currency(self):
        self.check("601 202 303 złożę zamówienie", "[PHONE] złożę zamówienie")

    def test_phone_split_across_lines(self):
        self.check("call 601 202\n303 please", "call [PHONE]\n[PHONE] please")

    def test_name_split_across_lines(self):
        self.check("this is Jan\nKowalski speaking", "this is [PERSON]\n[PERSON] speaking")

    def test_other_identifiers(self):
        self.check("tax 123 456 78 90", "tax [TAX_ID]")
        self.check("id 90010112345", "id [NATIONAL_ID]")
        self.check("tax PL1234567890", "tax PL[TAX_ID]")
        self.check("abroad +351912345678", "abroad +[NUMBER]")
        self.check("mail a.b@example.com now", "mail [EMAIL] now")
        self.check("PL61 1090 1014 0000 0712 1981 2874", "[ACCOUNT]")

    def test_identifiers_split_across_lines(self):
        self.check("123 456\n78 90", "[TAX_ID]\n[TAX_ID]")
        self.check("900101\n12345", "[NATIONAL_ID]\n[NATIONAL_ID]")
        self.check("61 1090 1014 0000\n0712 1981 2874", "[ACCOUNT]\n[ACCOUNT]")

    def test_amounts_stay(self):
        for amount in ["1 250 000 zl", "1 250 000,50 zł", "5 000-10 000 złotych", "10 000-150 000 PLN"]:
            self.check(f"it costs {amount}", f"it costs {amount}")


class WholeFile(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(WORK, ignore_errors=True)

    def add(self, path, header):
        source = WORK / "transcripts_dir" / path
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(f"{header}\n\n[00:00:01] this is Jan\n[00:00:02] Kowalski\n")

    def test_nothing_personal_in_names_or_content(self):
        for office in ["221234567", "104"]:
            name = f"2026-03-02_10-11-12_601202303_{office}_x"
            self.add(f"601202303/{name}.txt", "# Call 2026-03-02 10:11:12\n"
                     f"# Caller: 601202303  |  Office: {office}\n# File: {name}.mp3")
        self.add("Kowalski 601-202-303.txt", "# Kowalski 601-202-303.mp3")
        anonymize.main()
        target = WORK / "anonymized_dir"
        results = list(target.rglob("*.txt"))
        self.assertEqual(len(results), 3)  # no recording lost to a name clash
        for result in results:
            seen_by_llm = str(result.relative_to(target)) + result.read_text()
            for secret in ["601202303", "601-202-303", "Kowalski"]:
                self.assertNotIn(secret, seen_by_llm)
        self.assertEqual(sum("# Call 2026-03-02 10:11:12" in r.read_text() for r in results), 2)

    def test_stops_on_files_from_an_older_version(self):
        old = WORK / "anonymized_dir" / "2026-03-02_10-11-12_601202303_104_x.txt"
        old.parent.mkdir(parents=True)
        old.write_text("old")
        with self.assertRaises(SystemExit):
            anonymize.main()

    def test_same_caller_same_hash(self):
        self.assertEqual(anonymize.hash_number("601202303"), anonymize.hash_number("601202303"))
        self.assertNotEqual(anonymize.hash_number("601202303"), anonymize.hash_number("601202304"))


if __name__ == "__main__":
    unittest.main()
