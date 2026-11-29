import os
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO

from pymbook.maker import (
    main,
    markdown_to_updb,
    parse_markdown,
    write_updb,
)
from pymbook.pdb import PDBException, PDBFile


class MarkdownMakerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

    def path(self, name):
        return os.path.join(self.temp_dir.name, name)

    def test_parses_h1_and_h2_as_chapters(self):
        markdown = "# 第一章\n\n第一段\n\n## 第二章\n\n第二段\n"

        chapters = parse_markdown(markdown, "測試書")

        self.assertEqual(chapters, [
            ("第一章", "第一段"),
            ("第二章", "第二段"),
        ])

    def test_preamble_becomes_a_chapter_before_first_heading(self):
        markdown = "前言\n\n# 正文\n內容\n"

        chapters = parse_markdown(markdown, "測試書")

        self.assertEqual(chapters, [
            ("測試書", "前言"),
            ("正文", "內容"),
        ])

    def test_heading_inside_fence_is_preserved_as_text(self):
        markdown = "```md\n# not a chapter\n```\n"

        chapters = parse_markdown(markdown, "測試書")

        self.assertEqual(chapters, [
            ("測試書", "```md\n# not a chapter\n```"),
        ])

    def test_plain_markdown_uses_book_title(self):
        chapters = parse_markdown("Plain text\nSecond line", "Plain Book")

        self.assertEqual(chapters, [
            ("Plain Book", "Plain text\nSecond line"),
        ])

    def test_empty_markdown_is_rejected(self):
        with self.assertRaises(PDBException):
            parse_markdown(" \n\n ", "Empty")

    def test_writes_round_trip_updb(self):
        output = self.path("sample.updb")

        markdown_to_updb(
            "# 第一章\n\n第一段\n\n## 第二章\n\n第二段\n",
            output,
            "測試書",
        )

        book = PDBFile(output).parse()
        self.assertTrue(book.is_unicode)
        self.assertEqual(book.book_name, "測試書")
        self.assertEqual(book.contents, ["第一章", "第二章"])
        self.assertEqual(book.chapter(0), "第一段")
        self.assertEqual(book.chapter(1), "第二段")

    def test_writer_rejects_empty_chapters(self):
        with self.assertRaises(PDBException):
            write_updb(self.path("empty.updb"), "Book", [])

    def test_cli_creates_updb(self):
        markdown = self.path("source.md")
        output = self.path("made.updb")
        with open(markdown, "w", encoding="utf-8") as file_obj:
            file_obj.write("# Chapter\nText")

        result = main([markdown, output, "--title", "CLI Book"])

        self.assertEqual(result, 0)
        book = PDBFile(output).parse()
        self.assertEqual(book.book_name, "CLI Book")
        self.assertEqual(book.contents, ["Chapter"])
        self.assertEqual(book.chapter(0), "Text")

    def test_cli_reports_missing_input(self):
        stderr = StringIO()
        with redirect_stderr(stderr):
            result = main([
                self.path("missing.md"),
                self.path("made.updb"),
            ])

        self.assertEqual(result, 1)
        self.assertIn("missing.md", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
