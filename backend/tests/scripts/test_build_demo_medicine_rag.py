import unittest

from scripts.build_demo_medicine_rag import (
    build_documents,
    build_frontend_catalog,
    clean_condition_label,
)


RELATIONS = [
    {
        "pair_id": "a",
        "medicine": "ExampleMed",
        "condition": "Headache",
        "original_condition": "Headache",
        "condition_cleaning_action": "unchanged",
        "source_rows": 3,
        "unique_review_count": 2,
        "evidence_status": "patient_reported_unverified",
        "clinical_verified": False,
    },
    {
        "pair_id": "b",
        "medicine": "ExampleMed",
        "condition": "Fever",
        "original_condition": "Fever",
        "condition_cleaning_action": "unchanged",
        "source_rows": 2,
        "unique_review_count": 2,
        "evidence_status": "patient_reported_unverified",
        "clinical_verified": False,
    },
]


class DemoMedicineRagBuildTests(unittest.TestCase):
    def test_condition_cleanup_is_conservative(self):
        self.assertEqual(clean_condition_label("Panic Disorde"), ("Panic Disorder", "repaired_terminal_disorde"))
        self.assertEqual(clean_condition_label("amilial Mediterranean Feve"), (None, "leading_character_scrape_fragment"))
        self.assertEqual(clean_condition_label("Not Listed / Othe"), (None, "non_condition_placeholder"))
        self.assertEqual(clean_condition_label("von Willebrand's Disease"), ("von Willebrand's Disease", "unchanged"))

    def test_catalog_and_documents_share_the_same_medicines(self):
        catalog = build_frontend_catalog(RELATIONS)
        documents = build_documents(RELATIONS)

        self.assertEqual(len(catalog), 1)
        self.assertEqual(catalog[0]["conditions"], ["Fever", "Headache"])
        self.assertEqual(catalog[0]["unique_review_count"], 4)
        self.assertEqual(
            {item["medicine_name"] for item in catalog},
            {item.metadata["medicine_name"] for item in documents},
        )
        self.assertTrue(all(not item.metadata["clinical_verified"] for item in documents))


if __name__ == "__main__":
    unittest.main()
