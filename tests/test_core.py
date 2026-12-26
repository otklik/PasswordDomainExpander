import csv
import tempfile
import unittest
from pathlib import Path

from core import (
    DomainRule,
    expand_csv,
    export_domains_txt,
    extract_domains,
    load_rules,
    parse_origin,
    preview_expansion,
    save_rules,
    wipe_and_delete_file,
)


class TestPasswordDomainExpander(unittest.TestCase):
    def test_parse_origin_strips_userinfo_path_query(self):
        self.assertEqual(
            parse_origin("https://user:secret@accounts.google.com:443/v3/signin?foo=bar#baz"),
            "https://accounts.google.com",
        )
        self.assertEqual(parse_origin("http://localhost:8080/login"), "http://localhost:8080")
        self.assertEqual(parse_origin("http://example.com:80/a"), "http://example.com")
        self.assertIsNone(parse_origin("android://hash@com.example.app/"))
        self.assertIsNone(parse_origin(""))

    def _write_csv(self, path: Path, rows: list[dict[str, str]], fieldnames=None) -> None:
        cols = fieldnames or ["name", "url", "username", "password", "note"]
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=cols)
            writer.writeheader()
            writer.writerows(rows)

    def test_extract_domains_never_includes_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "dummy.csv"
            self._write_csv(
                src,
                [
                    {
                        "name": "Google",
                        "url": "https://google.com/login?token=TOPSECRET",
                        "username": "alice@example.com",
                        "password": "SUPER_SECRET_PASSWORD",
                        "note": "private note",
                    },
                    {
                        "name": "App",
                        "url": "android://abc@com.example/",
                        "username": "bob",
                        "password": "ANOTHER_SECRET",
                        "note": "",
                    },
                ],
            )
            report = extract_domains(src)
            serialized = repr(report)
            self.assertNotIn("SUPER_SECRET_PASSWORD", serialized)
            self.assertNotIn("ANOTHER_SECRET", serialized)
            self.assertNotIn("alice@example.com", serialized)
            self.assertNotIn("TOPSECRET", serialized)
            self.assertEqual(report.total_rows, 2)
            self.assertEqual(report.origin_counts, {"https://google.com": 1})
            self.assertEqual(report.non_http_schemes, {"android": 1})

    def test_bidirectional_expansion_and_idempotency(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "in.csv"
            out1 = Path(td) / "out1.csv"
            out2 = Path(td) / "out2.csv"
            self._write_csv(
                src,
                [
                    {"name": "G1", "url": "https://google.com", "username": "u1", "password": "p1", "note": "n1"},
                    {"name": "G2", "url": "https://accounts.google.com/v3/signin", "username": "u2", "password": "p2", "note": ""},
                    {"name": "VK", "url": "https://vk.com", "username": "u3", "password": "p3", "note": ""},
                    {"name": "App", "url": "android://xyz@app/", "username": "u4", "password": "p4", "note": ""},
                    # Duplicate row in source
                    {"name": "G1 dup", "url": "https://google.com/x", "username": "u1", "password": "p1", "note": "n1"},
                ],
            )
            rules = [
                DomainRule("Google", ["https://google.com", "https://accounts.google.com"], True),
                DomainRule("VK", ["https://vk.com", "https://id.vk.ru"], True),
                DomainRule("Disabled", ["https://vk.com", "https://vk.ru"], False),
            ]

            preview = preview_expansion(src, rules, deduplicate=True)
            res1 = expand_csv(src, out1, rules, deduplicate=True)
            self.assertEqual(preview.total_output_rows, res1.total_output_rows)
            self.assertEqual(res1.skipped_duplicates, 1)
            self.assertEqual(res1.added_rows, 3)  # G1->accounts, G2->google, VK->id.vk.ru
            self.assertEqual(res1.total_output_rows, 7)

            with out1.open("r", encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            pairs = {(r["url"], r["username"], r["password"]) for r in rows}
            self.assertIn(("https://accounts.google.com", "u1", "p1"), pairs)
            self.assertIn(("https://google.com", "u2", "p2"), pairs)
            self.assertIn(("https://id.vk.ru", "u3", "p3"), pairs)
            self.assertIn(("android://xyz@app/", "u4", "p4"), pairs)
            self.assertNotIn(("https://vk.ru", "u3", "p3"), pairs)

            # Second pass must be idempotent
            res2 = expand_csv(out1, out2, rules, deduplicate=True)
            self.assertEqual(res2.added_rows, 0)
            self.assertEqual(res2.total_output_rows, res1.total_output_rows)

    def test_rules_roundtrip_and_export_txt_and_wipe(self):
        with tempfile.TemporaryDirectory() as td:
            rules_path = Path(td) / "rules.json"
            rules = [DomainRule("Test", ["example.com", "https://id.example.com/login"], True)]
            save_rules(rules_path, rules)
            loaded = load_rules(rules_path)
            self.assertEqual(loaded[0].domains, ["https://example.com", "https://id.example.com"])

            src = Path(td) / "s.csv"
            txt = Path(td) / "domains.txt"
            self._write_csv(
                src,
                [{"name": "X", "url": "https://example.com/path?a=1", "username": "u", "password": "secret", "note": ""}],
            )
            count = export_domains_txt(src, txt)
            self.assertEqual(count, 1)
            self.assertEqual(txt.read_text(encoding="utf-8").strip(), "https://example.com")

            wipe_and_delete_file(src)
            self.assertFalse(src.exists())

    def test_default_rules_file_loads_cleanly(self):
        default_path = Path(__file__).resolve().parent.parent / "rules.default.json"
        rules = load_rules(default_path)
        self.assertEqual(len(rules), 1)
        self.assertFalse(rules[0].enabled)
        self.assertEqual(rules[0].domains, ["https://example.org", "https://login.example.org"])


if __name__ == "__main__":
    unittest.main()
