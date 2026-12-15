"""Offline unit tests for the documentation link checker."""

from __future__ import annotations

import runpy
import tempfile
import unittest
from pathlib import Path

CHECKER = runpy.run_path(str(Path(__file__).with_name("check-markdown-links.py")))
check = CHECKER["check"]
github_slug = CHECKER["github_slug"]


class MarkdownLinksTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "docs").mkdir()

    def write(self, name, contents):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(contents, encoding="utf-8")

    def test_valid_relative_anchor_and_percent_encoding(self):
        self.write("README.md", "[d](docs/a%20b.md#r%C3%A9sum%C3%A9)\n[local](#intro)\n# Intro\n")
        self.write("docs/a b.md", "# Résumé\n")
        self.assertEqual(check(self.root), [])

    def test_invalid_same_file_anchor(self):
        self.write("README.md", "# Existing\n[bad](#missing)\n")
        self.assertIn("unknown anchor", check(self.root)[0])

    def test_missing_target_and_unknown_anchor(self):
        self.write("README.md", "[bad](docs/missing.md)\n[anchor](docs/other.md#missing)\n")
        self.write("docs/other.md", "# Existing\n")
        result = check(self.root)
        self.assertEqual(len(result), 2)
        self.assertTrue(any("missing target" in e for e in result))
        self.assertTrue(any("unknown anchor" in e for e in result))

    def test_fenced_code_and_external_links_ignored(self):
        self.write("README.md", "\x60\x60\x60md\n[not-real](no.md)\n\x60\x60\x60\n[web](https://example.com/a)\n[email](mailto:test@example.com)\n")
        self.assertEqual(check(self.root), [])

    def test_directory_html_links_and_traversal(self):
        self.write("README.md", '<a href="docs/">Local</a>\n![image](docs/image.png)\n[x](../../outside)\n')
        self.write("docs/image.png", "fake")
        self.assertEqual(len(check(self.root)), 1)
        self.assertIn("outside repository", check(self.root)[0])

    def test_valid_parent_relative_link(self):
        self.write("README.md", "# Intro\n")
        self.write(
            "docs/guide.md",
            "[up](../README.md)\n[anchored](../README.md#intro)\n",
        )
        self.assertEqual(check(self.root), [])

    def test_duplicate_heading_slugs(self):
        self.write("README.md", "# Same\n# Same\n[link](#same-1)\n")
        self.assertEqual(check(self.root), [])
        self.assertEqual(github_slug("Éléments & facts"), "éléments--facts")

    def test_untrusted_javascript_url_rejected(self):
        self.write("README.md", "[bad](javascript:alert)\n")
        self.assertIn("unsafe javascript URL", check(self.root)[0])


if __name__ == "__main__":
    unittest.main()
