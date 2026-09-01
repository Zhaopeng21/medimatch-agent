import unittest

from medimatch.services.medicine_catalog_service import (
    get_medicine,
    load_medicine_catalogue,
    search_medicine_catalogue,
)


class MedicineCatalogServiceTests(unittest.TestCase):
    def test_catalogue_loads_curated_records(self):
        items = load_medicine_catalogue()

        self.assertEqual(len(items), 14)
        self.assertEqual(items[0].active_ingredient, "Amorolfine")
        self.assertTrue(all(item.source_urls for item in items))

    def test_search_supports_pharmac_product_examples(self):
        matches = search_medicine_catalogue("Canesten")

        self.assertEqual([item.active_ingredient for item in matches], ["Clotrimazole"])

    def test_public_schema_excludes_legacy_treatment_claims(self):
        paracetamol = get_medicine("paracetamol")

        self.assertIsNotNone(paracetamol)
        self.assertNotIn("legacy_treatment_evidence", paracetamol.model_dump())

    def test_unknown_ingredient_returns_none(self):
        self.assertIsNone(get_medicine("not-a-real-medicine"))


if __name__ == "__main__":
    unittest.main()
