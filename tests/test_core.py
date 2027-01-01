import json
import urllib.request
import sqlite3
import tempfile
import unittest
from pathlib import Path

from weblearner.core import (
    Page,
    PublicRedirectHandler,
    SearchResultsParser,
    TextExtractor,
    approved_domains,
    connect,
    evaluate_retrieval,
    feedback_entries,
    feedback_summary,
    extract_essence,
    is_approved,
    record_feedback,
    remove_source,
    retrieve,
    save_page,
    fetch_page,
    _validate_public_url,
)
from unittest.mock import patch


class SearchResultsParserTests(unittest.TestCase):
    def test_reads_result_links_with_different_attribute_order(self):
        parser = SearchResultsParser()
        parser.feed(
            '<a href="https://example.com/python" class="result-link">Python guide</a>'
            '<td class="result-snippet">A useful Python guide.</td>'
            '<a class="other result__a" href="https://example.com/sqlite">SQLite guide</a>'
            '<div class="result__snippet">A useful SQLite guide.</div>'
        )
        self.assertEqual(
            parser.links,
            [
                ("https://example.com/python", "Python guide"),
                ("https://example.com/sqlite", "SQLite guide"),
            ],
        )
        self.assertEqual(parser.snippets, ["A useful Python guide.", "A useful SQLite guide."])


class DomainPolicyTests(unittest.TestCase):
    def test_rejects_loopback_url(self):
        with self.assertRaisesRegex(ValueError, "Local and private"):
            _validate_public_url("http://127.0.0.1/private")

    def test_matches_domain_and_subdomains_but_not_suffix_lookalikes(self):
        approved = ["python.org"]
        self.assertTrue(is_approved("https://python.org/tutorial", approved))
        self.assertTrue(is_approved("https://docs.python.org/3/", approved))
        self.assertFalse(is_approved("https://notpython.org/", approved))

    def test_approved_redirect_cannot_leave_allowlist(self):
        handler = PublicRedirectHandler(["example.com"])
        request = urllib.request.Request("https://docs.example.com/start")
        with patch("weblearner.core._validate_public_url", side_effect=lambda url: url):
            with self.assertRaisesRegex(ValueError, "redirect left"):
                handler.redirect_request(request, None, 302, "Found", {}, "https://other.example.net/page")


class KnowledgeStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = connect(Path(self.temp_dir.name) / "knowledge.sqlite3")
        self.page = Page(
            "https://example.com/python-lists",
            "Python lists",
            "Python lists store ordered values. Lists can be changed after creation. "
            "They are useful for collecting related values in a program.",
        )
        self.source_id, _ = save_page(self.page, self.db, "approved")

    def tearDown(self):
        self.db.close()
        self.temp_dir.cleanup()

    def test_save_and_retrieve_source(self):
        hits = retrieve("Python lists", self.db)
        self.assertEqual(hits[0][0], self.source_id)
        self.assertIn("Python lists", hits[0][1])
        self.assertTrue(extract_essence(self.page.text))

    def test_answer_passage_is_selected_from_question_relevant_body_text(self):
        page = Page(
            "https://example.com/other-topic",
            "Software notes",
            "This opening paragraph describes unrelated deployment history in detail. "
            "List comprehensions create a new list by evaluating an expression for each item in an iterable. "
            "The last paragraph covers unrelated version-control settings and branch names.",
        )
        source_id, _ = save_page(page, self.db)
        hits = retrieve("list comprehensions", self.db)
        result = next(item for item in hits if item[0] == source_id)
        self.assertIn("List comprehensions create a new list", result[3])
        self.assertNotIn("deployment history", result[3])

    def test_feedback_is_saved_and_summarized(self):
        record_feedback(self.source_id, 4, "Relevant example", self.db)
        self.assertEqual(approved_domains(self.db), [])
        self.assertEqual(feedback_entries(self.db)[0][2:4], (4, "Relevant example"))
        summary = feedback_summary(self.db)
        self.assertEqual(summary[0][0], self.source_id)
        self.assertEqual(summary[0][2], 1)

    def test_repeated_positive_feedback_can_raise_source_rank(self):
        second_page = Page(
            "https://example.net/python-lists",
            "Python lists",
            self.page.text,
        )
        second_id, _ = save_page(second_page, self.db, "open")
        for _ in range(3):
            record_feedback(self.source_id, 5, "Useful", self.db)
            record_feedback(second_id, 1, "Not useful", self.db)
        hits = retrieve("Python lists", self.db)
        self.assertEqual(hits[0][0], self.source_id)

    def test_evaluation_scores_a_relevant_top_result(self):
        dataset = Path(self.temp_dir.name) / "questions.jsonl"
        dataset.write_text(
            json.dumps({"question": "Python lists", "relevant_urls": [self.page.url]}) + "\n",
            encoding="utf-8",
        )
        metrics = evaluate_retrieval(dataset, self.db, k=5)
        self.assertEqual(metrics["questions"], 1)
        self.assertEqual(metrics["recall_at_k"], 1.0)
        self.assertEqual(metrics["mrr_at_k"], 1.0)

    def test_remove_source_also_removes_feedback(self):
        record_feedback(self.source_id, 2, "Not useful", self.db)
        remove_source(self.source_id, self.db)
        self.assertEqual(retrieve("Python lists", self.db), [])
        self.assertEqual(feedback_entries(self.db), [])

    def test_existing_database_adds_new_source_mode_column(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.sqlite3"
        legacy = sqlite3.connect(legacy_path)
        legacy.execute("CREATE TABLE sources (id INTEGER PRIMARY KEY, url TEXT UNIQUE, title TEXT, fetched_at TEXT DEFAULT CURRENT_TIMESTAMP, body TEXT, essence TEXT)")
        legacy.execute("INSERT INTO sources(url,title,body,essence) VALUES(?,?,?,?)", ("https://example.org/old", "Old page", "body", "essence"))
        legacy.commit()
        legacy.close()
        migrated = connect(legacy_path)
        try:
            row = migrated.execute("SELECT source_mode FROM sources WHERE url=?", ("https://example.org/old",)).fetchone()
            self.assertEqual(row[0], "open")
            self.assertIsNotNone(migrated.execute("SELECT name FROM sqlite_master WHERE name='feedback'").fetchone())
        finally:
            migrated.close()


class FetchPageTests(unittest.TestCase):
    def test_extractor_ignores_definition_list_noise(self):
        parser = TextExtractor()
        parser.feed("<h2>Heading noise from page navigation</h2>"
                    "<h4>Nested section heading</h4>"
                    "<p>Python lists keep related values in order for a program.</p>"
                    "<dl><dt>append(value, /)</dt><dd>Internal reference syntax</dd></dl>"
                    "<p>Programs can use these values in loops and other operations.</p>")
        text = " ".join(parser.parts)
        self.assertIn("Python lists keep related values", text)
        self.assertNotIn("Internal reference syntax", text)
        self.assertNotIn("Heading noise", text)
        self.assertNotIn("Nested section", text)

    def test_fetch_extracts_readable_text_and_ignores_script(self):
        body = ("<html><head><title>Test Article</title></head><body>"
                "<script>ignore this private instruction string</script>"
                "<h1>Public heading</h1><p>This is a sufficiently long public article paragraph about software engineering concepts.</p>"
                "<p>It has another sentence so the extracted page has enough readable content for the prototype.</p>"
                "</body></html>").encode()

        class Headers:
            def get_content_type(self): return "text/html"
            def get_content_charset(self): return "utf-8"

        class Response:
            headers = Headers()
            def __enter__(self): return self
            def __exit__(self, *_): return None
            def read(self, _limit): return body
            def geturl(self): return "https://example.com/article"

        class Opener:
            def open(self, *_args, **_kwargs): return Response()

        with patch("weblearner.core._validate_public_url", side_effect=lambda url: url):
            with patch("weblearner.core.build_opener", return_value=Opener()):
                page = fetch_page("https://example.com/article")
        self.assertEqual(page.title, "Test Article")
        self.assertNotIn("Public heading", page.text)
        self.assertNotIn("private instruction", page.text)

    def test_fetch_rejects_non_html_content(self):
        class Headers:
            def get_content_type(self): return "application/pdf"
            def get_content_charset(self): return "utf-8"

        class Response:
            headers = Headers()
            def __enter__(self): return self
            def __exit__(self, *_): return None

        class Opener:
            def open(self, *_args, **_kwargs): return Response()

        with patch("weblearner.core._validate_public_url", side_effect=lambda url: url):
            with patch("weblearner.core.build_opener", return_value=Opener()):
                with self.assertRaisesRegex(ValueError, "Expected an HTML page"):
                    fetch_page("https://example.com/file.pdf")


if __name__ == "__main__":
    unittest.main()
