from pathlib import Path
import unittest
from unittest.mock import Mock

from apple_catalog import AppleCatalog, suggestions
from workspace import Row


class AppleCatalogTests(unittest.TestCase):
    def row(self, url, *, source="A", password="sample", generated=False):
        data = {"url": url, "username": "demo", "password": password, "note": ""}
        return Row(source, data, generated=generated)

    def test_bundled_catalog_is_valid(self):
        path = Path(__file__).resolve().parents[1] / "apple_shared.json"
        catalog = AppleCatalog.load(path)
        self.assertIn(("https://bsky.app", "https://bsky.social"), catalog.groups)

    def test_rejects_non_host_members(self):
        for domain in ("*.example.org", "example.org/path", "@example.org", "https://example.org"):
            path = Mock()
            path.read_text.return_value = f'{{"revision":"{"0"*40}","shared":[["a.example","{domain}"]]}}'
            with self.subTest(domain=domain), self.assertRaises(ValueError):
                AppleCatalog.load(path)

    def test_filters_by_exact_origin_and_source_and_does_not_chain(self):
        catalog = AppleCatalog("0"*40, (("https://a.example", "https://b.example"),
                                      ("https://b.example", "https://c.example")))
        ignored = [
            self.row("http://a.example"),
            self.row("https://a.example:444"),
            self.row("https://sub.a.example"),
            self.row("https://b.example", generated=True),
            self.row("https://c.example", source=""),
        ]
        self.assertFalse(list(suggestions(catalog, ignored, {"A"})))
        rows = [self.row("https://a.example/login?ignored=1")]
        match, = suggestions(catalog, rows, {"A"})
        self.assertEqual(match.sources, ("https://a.example",))
        self.assertEqual([row.origin for row in match.copies], ["https://b.example"])
        self.assertTrue(match.copies[0].generated)
        self.assertFalse(list(suggestions(catalog, rows + list(match.copies), {"A"})))

    def test_reports_conflicts_without_overwriting_target(self):
        catalog = AppleCatalog("0"*40, (("https://a.example", "https://b.example"),))
        rows = [self.row("https://a.example"), self.row("https://b.example", password="different")]
        match, = suggestions(catalog, rows, {"A"})
        self.assertEqual(match.conflicts, 2)
        self.assertEqual(len(match.copies), 2)
        self.assertEqual(len(rows), 2)
