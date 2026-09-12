from unittest.mock import patch

from medimatch.ai.rag.medicine_retriever import MedicineCandidate
from medimatch.ai.tools.medicine_presenter import GENERAL_MEDICINE_DISCLAIMER
from medimatch.ai.tools.medicine_tool import SAFETY_FALLBACK, _generate, _search_terms, get_medicine_link
from medimatch.ai.schemas import ProductAnswer
from medimatch.ai.tools.nz_product_verifier import ProductEvidence, identity_has_page_evidence


CASE_SUMMARY = (
    "Primary symptom: sneezing and runny nose\n"
    "Duration: 3 days\n"
    "Severity: mild\n"
    "Location: Auckland\n"
    "Red flags: not reported (not necessarily assessed)\n"
    "Risk questions answered: True\n"
    "Explicitly denied: breathing difficulty, facial swelling\n"
    "Associated symptoms: itchy watery eyes\n"
    "Relevant context: pollen trigger\n"
    "Retrieval topic: Allergic Rhinitis"
)
CANDIDATE = MedicineCandidate(
    medicine_name="Loratadine",
    treats="Allergic Rhinitis",
    composition="loratadine",
    side_effects="Read the product label.",
    candidate_id="candidate-loratadine",
)


@patch("medimatch.ai.tools.medicine_tool._generate", return_value="grounded answer")
@patch("medimatch.ai.tools.medicine_tool.retrieve_ranked_candidates", return_value=[CANDIDATE])
def test_minor_case_uses_topic_and_symptoms_for_rag(mock_retrieve, mock_generate):
    answer = get_medicine_link.invoke(CASE_SUMMARY)

    assert answer == "grounded answer"
    mock_retrieve.assert_called_once_with(
        "Allergic Rhinitis", "sneezing and runny nose itchy watery eyes", limit=20
    )
    assert mock_generate.call_args.args[2] == [CANDIDATE]


@patch("medimatch.ai.tools.medicine_tool.retrieve_ranked_candidates", return_value=[])
def test_empty_rag_result_has_deterministic_fallback(_retrieve):
    answer = get_medicine_link.invoke(CASE_SUMMARY)

    assert SAFETY_FALLBACK in answer
    assert GENERAL_MEDICINE_DISCLAIMER in answer


def product(*, title: str, ingredients: str) -> ProductEvidence:
    return ProductEvidence(
        product_id="product-1",
        title=title,
        url="https://www.chemistwarehouse.co.nz/buy/1/example",
        ingredients=ingredients,
        warnings="Read the label.",
        uses="General product information.",
        fetched_at="2026-09-10T00:00:00+00:00",
        sha256="0" * 64,
    )


def test_product_identity_can_be_anchored_by_confirmed_ingredient():
    assert identity_has_page_evidence(
        CANDIDATE, product(title="NZ Allergy Tablets", ingredients="Contains loratadine 10 mg")
    )


def test_combination_requires_every_component():
    combination = MedicineCandidate(
        medicine_name="Loratadine / pseudoephedrine",
        treats="Nasal Congestion",
        composition="loratadine / pseudoephedrine",
        side_effects="Read the product label.",
        candidate_id="candidate-combination",
    )
    assert not identity_has_page_evidence(
        combination, product(title="Loratadine Tablets", ingredients="Contains loratadine 10 mg")
    )


def test_exact_identity_search_uses_original_name_and_confirmed_ingredient():
    candidate = MedicineCandidate(
        medicine_name="Clarityn",
        treats="Allergic Rhinitis",
        composition="loratadine",
        side_effects="",
        candidate_id="candidate-1",
        identity_status="exact_unique",
        canonical_ingredients=("loratadine",),
    )

    assert _search_terms(candidate) == ("Clarityn", "loratadine")


def test_unmatched_identity_search_uses_only_original_name():
    candidate = MedicineCandidate(
        medicine_name="Unknown US brand",
        treats="Allergic Rhinitis",
        composition="",
        side_effects="",
        candidate_id="candidate-1",
        identity_status="unmatched",
    )

    assert _search_terms(candidate) == ("Unknown US brand",)


def test_combination_search_does_not_split_confirmed_components():
    candidate = MedicineCandidate(
        medicine_name="Combination brand",
        treats="Nasal Congestion",
        composition="loratadine / pseudoephedrine",
        side_effects="",
        candidate_id="candidate-1",
        identity_status="exact_unique",
        canonical_ingredients=("loratadine", "pseudoephedrine"),
        is_combination=True,
    )

    assert _search_terms(candidate) == (
        "Combination brand",
        "loratadine / pseudoephedrine",
    )


@patch("medimatch.ai.tools.medicine_tool._answer")
@patch("medimatch.ai.tools.medicine_tool.find_products")
def test_generate_tries_later_unmatched_candidate_without_selection_model(mock_find, mock_answer):
    first = MedicineCandidate(
        medicine_name="Missing brand",
        treats="Allergic Rhinitis",
        composition="",
        side_effects="",
        candidate_id="candidate-missing",
        identity_status="unmatched",
    )
    second = MedicineCandidate(
        medicine_name="Available brand",
        treats="Allergic Rhinitis",
        composition="",
        side_effects="",
        candidate_id="candidate-available",
        identity_status="unmatched",
    )
    found = product(title="Available brand Allergy Tablets", ingredients="Available brand")
    mock_find.side_effect = lambda term: ([], "no_verified_product") if term == "Missing brand" else ([found], "found")
    mock_answer.return_value = ProductAnswer(
        candidate_id="candidate-available",
        product_id=found.product_id,
        supported=True,
        ingredient_quote="Available brand",
        reason="Supported by supplied evidence.",
        caution="Read the label.",
    )

    answer = _generate("case", "question", [first, second], True)

    assert "Available brand Allergy Tablets" in answer
    assert mock_find.call_count == 2
