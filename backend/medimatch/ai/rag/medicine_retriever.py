"""Small FAISS-only retrieval adapter for medicine candidates."""

from dataclasses import dataclass
from hashlib import sha256
import re
import logging
from time import perf_counter

from medimatch.ai.rag.vector_store import load_vector_db
from medimatch.core.observability import log_event


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MedicineCandidate:
    medicine_name: str
    treats: str
    composition: str
    side_effects: str
    evidence_status: str = ""
    unique_review_count: int = 0
    source: str = ""
    candidate_id: str = ""
    distance: float = 0.0
    composition_basis: str = "unknown"
    risk_category: str = "unknown"
    drug_id: str = ""
    relation_id: str = ""
    identity_status: str = "not_checked"
    canonical_ingredients: tuple[str, ...] = ()
    is_combination: bool | None = None
    retrieval_status: str = ""
    clinical_status: str = ""
    classification_summary: str = ""
    warning_codes: tuple[str, ...] = ()

    def as_prompt_text(self) -> str:
        return (
            f"Medicine: {self.medicine_name}\n"
            f"Candidate ID: {self.candidate_id}\n"
            f"Patient-reported condition association: {self.treats}\n"
            f"Documented composition: {self.composition or 'Unknown; do not infer from the medicine name'}\n"
            f"Risk category: {self.risk_category}\n"
            f"Caution evidence: {self.side_effects or 'Not listed'}\n"
            f"Evidence status: {self.evidence_status or 'not specified'}\n"
            f"Unique patient-review count: {self.unique_review_count}\n"
            f"Source: {self.source or 'not specified'}\n"
            f"Identity status: {self.identity_status}\n"
            f"Confirmed canonical ingredients: {', '.join(self.canonical_ingredients) or 'None'}\n"
            f"Combination status: {self.is_combination if self.is_combination is not None else 'unknown'}\n"
            f"Classification summary: {self.classification_summary or 'unknown'}\n"
            f"Warnings: {', '.join(self.warning_codes) or 'none recorded'}"
        )


def _text_tuple(value) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(text for item in value if (text := str(item).strip()))


def _candidate_from_document(document, distance: float = 0.0) -> MedicineCandidate | None:
    metadata = document.metadata
    name = str(metadata.get("medicine_name", "")).strip()
    treats = str(metadata.get("treats", "")).strip()
    if not name or not treats:
        return None
    canonical_ingredients = _text_tuple(metadata.get("canonical_ingredients"))
    return MedicineCandidate(
        medicine_name=name,
        treats=treats,
        composition=("" if metadata.get("composition_basis") == "dataset_medicine_search_name_not_verified_ingredient" else str(metadata.get("composition", "")).strip()),
        side_effects=str(metadata.get("side_effects", "")).strip(),
        evidence_status=str(metadata.get("evidence_status", "")).strip(),
        unique_review_count=int(metadata.get("unique_review_count", 0) or 0),
        source=str(metadata.get("source", "")).strip(),
        candidate_id=str(metadata.get("pair_id") or sha256(f"{name}|{treats}".encode()).hexdigest()[:20]),
        distance=distance,
        composition_basis=str(metadata.get("composition_basis", "unknown")),
        risk_category=str(metadata.get("risk_category", "unknown")),
        drug_id=str(metadata.get("drug_id", "")).strip(),
        relation_id=str(metadata.get("relation_id") or metadata.get("pair_id") or "").strip(),
        identity_status=str(metadata.get("identity_status", "not_checked")).strip(),
        canonical_ingredients=canonical_ingredients,
        is_combination=metadata.get("is_combination") if isinstance(metadata.get("is_combination"), bool) else None,
        retrieval_status=str(metadata.get("retrieval_status", "")).strip(),
        clinical_status=str(metadata.get("clinical_status") or metadata.get("evidence_status") or "").strip(),
        classification_summary=str(metadata.get("classification_summary", "")).strip(),
        warning_codes=_text_tuple(metadata.get("warning_codes")),
    )


def retrieve_medicine_candidates(query: str, limit: int = 5) -> list[MedicineCandidate]:
    """Return a small set of candidate records from the existing FAISS index."""
    started = perf_counter()
    vector_db = load_vector_db()
    if not vector_db:
        log_event(
            logger,
            logging.WARNING,
            "rag_retrieval_unavailable",
            duration_ms=round((perf_counter() - started) * 1000, 2),
        )
        return []
    try:
        documents = vector_db.similarity_search_with_score(query, k=limit)
    except Exception as error:
        log_event(
            logger,
            logging.WARNING,
            "rag_retrieval_failed",
            error_type=type(error).__name__,
            duration_ms=round((perf_counter() - started) * 1000, 2),
        )
        return []
    candidates = [candidate for document, distance in documents if (candidate := _candidate_from_document(document, float(distance)))]
    log_event(
        logger,
        logging.INFO,
        "rag_retrieval_completed",
        candidate_count=len(candidates),
        duration_ms=round((perf_counter() - started) * 1000, 2),
    )
    return candidates


def retrieve_ranked_candidates(topic: str, symptoms: str, limit: int = 20) -> list[MedicineCandidate]:
    """Retrieve, rank and deduplicate candidates without excluding unknown identities."""
    candidates = retrieve_medicine_candidates(f"{topic} {symptoms}".strip(), limit)
    return _rank_and_deduplicate(candidates, topic)


def _rank_and_deduplicate(
    candidates: list[MedicineCandidate], topic: str
) -> list[MedicineCandidate]:
    """Keep relevance primary and use identity status only as a ranking signal."""
    tokens = set(re.findall(r"[a-z]+", topic.casefold()))

    def rank(candidate):
        condition = candidate.treats.casefold()
        overlap = len(tokens & set(re.findall(r"[a-z]+", condition))) / max(1, len(tokens))
        exact = bool(topic.strip()) and condition == topic.strip().casefold()
        # Exact identity is a bonus, never a gate. Unmatched and ambiguous records
        # remain available for later retailer-page verification.
        identity_priority = {
            "exact_unique": 0,
            "not_checked": 1,
            "unmatched": 2,
            "ambiguous": 3,
        }.get(candidate.identity_status, 1)
        combination = candidate.is_combination is True or bool(
            re.search(r"[/+]", candidate.medicine_name)
        )
        high_risk = candidate.risk_category in {"prescription", "controlled", "injection"}
        return (
            high_risk,
            not exact,
            -overlap,
            identity_priority,
            combination,
            -candidate.unique_review_count,
            candidate.distance,
            candidate.candidate_id,
        )

    ranked = sorted(candidates, key=rank)
    deduplicated = []
    seen: set[str] = set()
    for candidate in ranked:
        key = candidate.drug_id or " ".join(
            re.findall(r"[a-z0-9]+", candidate.medicine_name.casefold())
        )
        if key in seen:
            continue
        seen.add(key)
        deduplicated.append(candidate)
    return deduplicated


def retrieve_named_medicine_candidates(question: str) -> list[MedicineCandidate]:
    """Require the whole candidate name, not just a generic first brand token."""
    question_words = " " + " ".join(re.findall(r"[a-z0-9]+", question.casefold())) + " "
    return [
        candidate
        for candidate in retrieve_medicine_candidates(question, 20)
        if " " + " ".join(re.findall(r"[a-z0-9]+", candidate.medicine_name.casefold())) + " " in question_words
    ]
