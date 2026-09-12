import unittest

from scripts.prepare_allergic_rhinitis_rag import (
    parse_classification,
    parse_guidance_html,
)


SOURCE = {
    "document_id": "test-doc",
    "title": "Test guidance",
    "document_type": "health_guidance",
    "url": "https://example.test/guidance",
    "document_date": "2026-01-01",
    "topic": "seasonal_allergic_rhinitis",
    "medicine": "",
}


class AllergicRhinitisPreparationTests(unittest.TestCase):
    def test_html_sections_are_stable_and_navigation_is_excluded(self):
        raw = b"""
        <html><nav><p>Menu that must not be indexed.</p></nav><main>
        <h1>Hay fever</h1><p>Seasonal allergic rhinitis has typical nose and eye symptoms.</p>
        <h2>When to get help</h2><p>Seek professional help when important warning signs occur.</p>
        </main></html>
        """
        first, issues = parse_guidance_html(SOURCE, raw)
        second, _ = parse_guidance_html(SOURCE, raw)
        self.assertEqual(issues, [])
        self.assertEqual(first, second)
        self.assertNotIn("Menu", " ".join(item["text"] for item in first))
        self.assertEqual(len({item["chunk_id"] for item in first}), len(first))

    def test_classification_keeps_every_condition_row(self):
        source = {**SOURCE, "document_type": "classification"}
        raw = b"""
        <table class="Listing"><tr><th>Ingredient</th><th>Conditions</th><th>Class</th></tr>
        <tr><td>cetirizine</td><td>oral except specified form</td><td>Pharmacy Only</td></tr>
        <tr><td>cetirizine</td><td>solid oral, 10 mg, five day pack</td><td>General Sale</td></tr>
        <tr><td>unrelated</td><td></td><td>Prescription</td></tr></table>
        """
        chunks, issues = parse_classification(source, raw)
        self.assertEqual(issues, [])
        self.assertEqual(len(chunks), 2)
        self.assertTrue(any("five day pack" in item["text"] for item in chunks))


if __name__ == "__main__":
    unittest.main()
