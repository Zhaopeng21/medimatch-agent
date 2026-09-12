from types import SimpleNamespace

from medimatch.ai.rag.medicine_retriever import (
    MedicineCandidate,
    _candidate_from_document,
    _rank_and_deduplicate,
)


def test_candidate_reads_rag_schema_v1_metadata():
    document = SimpleNamespace(
        metadata={
            "medicine_name": "Example medicine",
            "treats": "Allergic Rhinitis",
            "composition": "example ingredient",
            "composition_basis": "nz_exact_identity_match",
            "pair_id": "relation-1",
            "drug_id": "drug-1",
            "relation_id": "relation-1",
            "identity_status": "exact_unique",
            "canonical_ingredients": ["example ingredient"],
            "is_combination": False,
            "retrieval_status": "searchable",
            "clinical_status": "patient_reported_unverified",
            "classification_summary": "single_record",
            "warning_codes": [],
        }
    )

    candidate = _candidate_from_document(document, 0.25)

    assert candidate is not None
    assert candidate.drug_id == "drug-1"
    assert candidate.relation_id == "relation-1"
    assert candidate.identity_status == "exact_unique"
    assert candidate.canonical_ingredients == ("example ingredient",)
    assert candidate.is_combination is False
    assert candidate.retrieval_status == "searchable"


def test_candidate_keeps_unmatched_record_without_inventing_ingredients():
    document = SimpleNamespace(
        metadata={
            "medicine_name": "Unknown brand",
            "treats": "Headache",
            "composition": "",
            "composition_basis": "identity_unverified",
            "identity_status": "unmatched",
            "canonical_ingredients": [],
            "retrieval_status": "searchable_with_warning",
            "warning_codes": ["identity_unmatched"],
        }
    )

    candidate = _candidate_from_document(document)

    assert candidate is not None
    assert candidate.identity_status == "unmatched"
    assert candidate.canonical_ingredients == ()
    assert candidate.warning_codes == ("identity_unmatched",)
    assert candidate.composition == ""


def _candidate(name, condition, *, identity="unmatched", drug_id="", reviews=1, distance=0.5):
    return MedicineCandidate(
        medicine_name=name,
        treats=condition,
        composition="",
        side_effects="",
        identity_status=identity,
        drug_id=drug_id,
        unique_review_count=reviews,
        distance=distance,
    )


def test_ranking_keeps_relevance_ahead_of_identity_status():
    relevant_unmatched = _candidate("Relevant", "Headache", identity="unmatched")
    unrelated_exact = _candidate("Unrelated", "Allergic Rhinitis", identity="exact_unique")

    ranked = _rank_and_deduplicate([unrelated_exact, relevant_unmatched], "Headache")

    assert ranked == [relevant_unmatched, unrelated_exact]


def test_exact_identity_is_bonus_and_unmatched_is_not_removed():
    unmatched = _candidate("Unknown brand", "Headache", identity="unmatched")
    exact = _candidate("Known ingredient", "Headache", identity="exact_unique")

    ranked = _rank_and_deduplicate([unmatched, exact], "Headache")

    assert ranked == [exact, unmatched]


def test_duplicate_drug_relations_keep_best_ranked_candidate():
    weaker = _candidate("Same medicine", "Pain", drug_id="drug-1", reviews=2)
    stronger = _candidate("Same medicine", "Headache", drug_id="drug-1", reviews=20)
    other = _candidate("Other medicine", "Headache", drug_id="drug-2")

    ranked = _rank_and_deduplicate([weaker, other, stronger], "Headache")

    assert len(ranked) == 2
    assert stronger in ranked
    assert weaker not in ranked
