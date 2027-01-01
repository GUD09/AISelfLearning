import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from weblearner.core import (
    Page,
    SearchResultsParser,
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
)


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
    def test_matches_domain_and_subdomains_but_not_suffix_lookalikes(self):
        approved = ["python.org"]
        self.assertTrue(is_approved("https://python.org/tutorial", approved))
        self.assertTrue(is_approved("https://docs.python.org/3/", approved))
        self.assertFalse(is_approved("https://notpython.org/", approved))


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


if __name__ == "__main__":
    unittest.main()
