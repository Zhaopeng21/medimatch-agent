import pytest

from medimatch.ai.rag.knowledge_schema import DrugIdentity, IdentityStatus, NameType, RetrievalStatus
from scripts.migrate_medicine_rag_v1 import clean_condition_label, normalize_name


def test_normalization_is_conservative():
    assert normalize_name("  LORATADINE  ") == "loratadine"
    assert normalize_name("A / B") == "a / b"


def test_condition_cleaning_preserves_or_explicitly_excludes():
    assert clean_condition_label("Allergic Rhinitis") == ("Allergic Rhinitis", "unchanged")
    assert clean_condition_label("Not Listed / Othe") == (None, "non_condition_placeholder")


def test_schema_status_values_are_separate():
    assert IdentityStatus.UNMATCHED.value == "unmatched"
    assert RetrievalStatus.SEARCHABLE_WITH_WARNING.value == "searchable_with_warning"


def test_unmatched_identity_cannot_claim_canonical_ingredients():
    with pytest.raises(ValueError):
        DrugIdentity(
            drug_id="drug-example",
            source_drug_name="Example",
            normalized_drug_name="example",
            name_type=NameType.UNKNOWN,
            canonical_ingredients=["invented ingredient"],
            identity_status=IdentityStatus.UNMATCHED,
        )
