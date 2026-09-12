"""Versioned data contracts for the medicine RAG knowledge pipeline.

These models describe evidence; they do not decide whether a medicine should be
recommended to a patient. Runtime output policy is intentionally separate.
"""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


SCHEMA_VERSION = "1.0"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceType(str, Enum):
    DATASET = "dataset"
    MEDSAFE_CLASSIFICATION = "medsafe_classification"
    PHARMAC_SCHEDULE = "pharmac_schedule"
    RETAILER_PRODUCT_PAGE = "retailer_product_page"


class IdentityStatus(str, Enum):
    EXACT_UNIQUE = "exact_unique"
    AMBIGUOUS = "ambiguous"
    UNMATCHED = "unmatched"
    NOT_CHECKED = "not_checked"


class NameType(str, Enum):
    INGREDIENT = "ingredient"
    BRAND = "brand"
    COMBINATION = "combination"
    UNKNOWN = "unknown"


class ClinicalStatus(str, Enum):
    PATIENT_REPORTED_UNVERIFIED = "patient_reported_unverified"
    SOURCE_DOCUMENT_SUPPORTED = "source_document_supported"
    REVIEW_REQUIRED = "review_required"
    REJECTED = "rejected"


class RetrievalStatus(str, Enum):
    SEARCHABLE = "searchable"
    SEARCHABLE_WITH_WARNING = "searchable_with_warning"
    EXCLUDED_DATA_QUALITY = "excluded_data_quality"


class ProductStatus(str, Enum):
    VERIFIED = "verified"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"
    NOT_CHECKED = "not_checked"
    LOOKUP_UNAVAILABLE = "lookup_unavailable"


class ProductIdentityStatus(str, Enum):
    EXACT_SUPPORTED = "exact_supported"
    AMBIGUOUS = "ambiguous"
    UNSUPPORTED = "unsupported"


class SourceReference(StrictModel):
    source_id: str
    source_type: SourceType
    source_name: str
    source_file: str | None = None
    source_url: HttpUrl | None = None
    source_location: str | None = None
    snapshot_date: str | None = None
    retrieved_at: str | None = None
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class DrugIdentity(StrictModel):
    schema_version: str = SCHEMA_VERSION
    drug_id: str
    source_drug_name: str
    normalized_drug_name: str
    name_type: NameType
    canonical_ingredients: list[str] = Field(default_factory=list)
    candidate_identities: list[str] = Field(default_factory=list)
    is_combination: bool | None = None
    identity_status: IdentityStatus
    identity_match_methods: list[str] = Field(default_factory=list)
    identity_evidence_ids: list[str] = Field(default_factory=list)
    identity_notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_identity_claim(self):
        if self.identity_status != IdentityStatus.EXACT_UNIQUE and self.canonical_ingredients:
            raise ValueError("canonical_ingredients require an exact unique identity")
        if self.identity_status == IdentityStatus.EXACT_UNIQUE and not self.canonical_ingredients:
            raise ValueError("exact unique identity requires canonical_ingredients")
        return self


class DrugConditionEvidence(StrictModel):
    schema_version: str = SCHEMA_VERSION
    relation_id: str
    drug_id: str
    source_condition: str
    normalized_condition: str | None
    condition_aliases: list[str] = Field(default_factory=list)
    symptom_terms: list[str] = Field(default_factory=list)
    retrieval_terms_source: str | None = None
    condition_normalization_action: str
    evidence_type: str = "patient_review_association"
    evidence_count: int = Field(ge=0)
    source_row_count: int = Field(ge=0)
    clinical_status: ClinicalStatus
    retrieval_status: RetrievalStatus
    warning_codes: list[str] = Field(default_factory=list)
    source_record_ids: list[str] = Field(default_factory=list)
    source_evidence_ids: list[str] = Field(default_factory=list)


class NZClassificationEvidence(StrictModel):
    schema_version: str = SCHEMA_VERSION
    classification_id: str
    drug_id: str
    ingredient: str
    classification: str
    conditions_text: str
    formulation: str | None = None
    route: str | None = None
    strength: str | None = None
    population_limits: str | None = None
    source_evidence_id: str


class NZProductEvidence(StrictModel):
    schema_version: str = SCHEMA_VERSION
    product_id: str
    drug_id: str
    product_name: str
    ingredients_text: str
    parsed_ingredients: list[str] = Field(default_factory=list)
    formulation: str | None = None
    route: str | None = None
    strength: str | None = None
    warnings_text: str
    uses_text: str
    product_url: HttpUrl
    identity_verification_status: ProductIdentityStatus
    verification_method: str
    source_evidence_id: str


class MedicineRAGMetadata(StrictModel):
    schema_version: str = SCHEMA_VERSION
    document_id: str
    relation_id: str
    drug_id: str
    source_drug_name: str
    normalized_condition: str
    condition_aliases: list[str] = Field(default_factory=list)
    symptom_terms: list[str] = Field(default_factory=list)
    retrieval_terms_source: str | None = None
    canonical_ingredients: list[str] = Field(default_factory=list)
    identity_status: IdentityStatus
    is_combination: bool | None = None
    evidence_type: str
    evidence_count: int = Field(ge=0)
    clinical_status: ClinicalStatus
    classification_summary: str
    classification_evidence_ids: list[str] = Field(default_factory=list)
    nz_product_status: ProductStatus = ProductStatus.NOT_CHECKED
    nz_product_ids: list[str] = Field(default_factory=list)
    retrieval_status: RetrievalStatus
    warning_codes: list[str] = Field(default_factory=list)
    source_dataset: str
    source_record_ids: list[str] = Field(default_factory=list)
    build_id: str


class MedicineRAGDocument(StrictModel):
    page_content: str = Field(min_length=1)
    metadata: MedicineRAGMetadata
