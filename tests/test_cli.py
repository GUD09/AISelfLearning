import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from weblearner.cli import main
from weblearner.core import Page


class CliWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp_dir.name) / "knowledge.sqlite3")

    def tearDown(self):
        self.temp_dir.cleanup()

    def run_cli(self, *args):
        output = io.StringIO()
        with patch.dict(os.environ, {"WEBLEARNER_DB": self.db_path}):
            with patch.object(sys, "argv", ["weblearner", *args]):
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                    result = main()
        return result, output.getvalue()

    def test_approved_domain_add_ask_feedback_and_remove_flow(self):
        result, output = self.run_cli("approve-domain", "example.org")
        self.assertEqual(result, 0)
        self.assertIn("Approved example.org", output)

        page = Page(
            "https://docs.example.org/python",
            "Python guide",
            "Python is a programming language. Python guides explain variables, functions, and modules. "
            "This article describes basic software engineering with Python examples.",
        )
        with patch("weblearner.cli.fetch_page", return_value=page):
            result, output = self.run_cli("add", page.url, "--mode", "approved")
        self.assertEqual(result, 0)
        self.assertIn("Saved #1", output)

        result, output = self.run_cli("ask", "Python guide")
        self.assertEqual(result, 0)
        self.assertIn("source #1", output)
        self.assertIn(page.url, output)

        result, output = self.run_cli("feedback", "1", "5", "useful", "source")
        self.assertEqual(result, 0)
        self.assertIn("5/5", output)
        result, output = self.run_cli("feedback-list")
        self.assertEqual(result, 0)
        self.assertIn("useful source", output)

        result, output = self.run_cli("remove-source", "1")
        self.assertEqual(result, 0)
        self.assertIn("Removed source #1", output)
        result, output = self.run_cli("status")
        self.assertIn("Saved sources: 0", output)

    def test_approved_add_rejects_url_before_fetch(self):
        self.run_cli("approve-domain", "example.org")
        with patch("weblearner.cli.fetch_page") as fetch:
            result, output = self.run_cli("add", "https://other.example.net/article", "--mode", "approved")
        self.assertEqual(result, 2)
        self.assertIn("outside your approved domains", output)
        fetch.assert_not_called()

    def test_approved_search_filters_results(self):
        self.run_cli("approve-domain", "example.org")
        candidates = [
            ("Approved result", "https://docs.example.org/page", "allowed"),
            ("Open result", "https://elsewhere.net/page", "filtered out"),
        ]
        with patch("weblearner.cli.search_web", return_value=candidates):
            result, output = self.run_cli("search", "--mode", "approved", "python")
        self.assertEqual(result, 0)
        self.assertIn("Approved result", output)
        self.assertNotIn("Open result", output)


if __name__ == "__main__":
    unittest.main()
