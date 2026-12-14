"""Gemini parser tests with a fake HTTP layer (no network, no key)."""
import json
import unittest

from voice_editor.csvdoc import CsvDocument
from voice_editor.llm import GeminiParser, build_prompt, explain_error, to_command
from voice_editor.parser import AddRow, Adjust, DeleteRow, SetValue, Undo

DOC = CsvDocument.parse("item,quantity,unit\nbooks,20,pcs\ntomatoes,24,kg\n")


def fake(answer: dict, seen: dict):
    def post(url, headers, body):
        seen.update(url=url, headers=headers, body=body)
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]}
    return post


class GeminiParserTest(unittest.TestCase):
    def test_took_three_books_becomes_subtract(self):
        seen = {}
        cmd = GeminiParser("k", post=fake({"action": "adjust", "item": "books", "delta": -3}, seen)).parse("I took 3 books", DOC)
        self.assertEqual(cmd, Adjust("books", -3.0))
        self.assertNotIn("k", seen["url"])                       # key not in URL
        self.assertEqual(seen["headers"]["x-goog-api-key"], "k")
        sent = json.dumps(seen["body"])
        self.assertIn("I took 3 books", sent)
        self.assertNotIn("24", sent)                             # cell values are not sent

    def test_item_must_exist(self):
        self.assertIsNone(to_command({"action": "adjust", "item": "pens", "delta": -1}, DOC))

    def test_item_case_is_matched_to_file(self):
        self.assertEqual(to_command({"action": "set", "item": "Books", "value": "twelve"}, DOC), SetValue("books", None, "12"))

    def test_unknown_column_falls_back_to_default(self):
        self.assertEqual(to_command({"action": "set", "item": "books", "column": "colour", "value": "5"}, DOC), SetValue("books", None, "5"))

    def test_add_delete_undo_unknown(self):
        self.assertEqual(to_command({"action": "add_row", "item": "garlic", "value": "10"}, DOC), AddRow("garlic", "10"))
        self.assertIsNone(to_command({"action": "add_row", "item": "books"}, DOC))
        self.assertEqual(to_command({"action": "delete_row", "item": "tomatoes"}, DOC), DeleteRow("tomatoes"))
        self.assertIsInstance(to_command({"action": "undo"}, DOC), Undo)
        self.assertIsNone(to_command({"action": "unknown"}, DOC))
        self.assertIsNone(to_command({"action": "adjust", "item": "books", "delta": 0}, DOC))

    def test_prompt_lists_items_and_columns(self):
        p = build_prompt("3 books out", DOC)
        self.assertIn("books, tomatoes", p)
        self.assertIn("item, quantity, unit", p)


    def test_quota_error_is_readable(self):
        body = json.dumps({"error": {"code": 429, "status": "RESOURCE_EXHAUSTED",
            "message": "Quota exceeded for metric: generate_content_free_tier_requests, limit: 0",
            "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "41s"}]}})
        m = explain_error(429, body)
        self.assertIn("limit: 0", m)
        self.assertIn("Retry in 41s", m)
        self.assertIn("aistudio.google.com/rate-limit", m)
        self.assertIn("HTTP 500", explain_error(500, "not json"))


if __name__ == "__main__":
    unittest.main()
