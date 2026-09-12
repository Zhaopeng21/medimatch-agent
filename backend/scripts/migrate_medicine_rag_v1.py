"""Migrate existing cleaned medicine evidence into RAG Schema v1 JSONL.

No LLM, network request, embedding, FAISS build, or live-index replacement is
performed here. Output is deterministic for identical inputs.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

# Support the same direct-script command used by the other data-pipeline tools.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from medimatch.ai.rag.knowledge_schema import (
    ClinicalStatus,
    DrugConditionEvidence,
    DrugIdentity,
    IdentityStatus,
    MedicineRAGDocument,
    MedicineRAGMetadata,
    NameType,
    NZClassificationEvidence,
    ProductStatus,
    RetrievalStatus,
    SCHEMA_VERSION,
    SourceReference,
    SourceType,
)


CLEANED_ROOT = BACKEND_ROOT / "data" / "external" / "uci_drugs_com" / "cleaned"
NZ_ROOT = CLEANED_ROOT / "nz_matches"
RELATIONS_PATH = CLEANED_ROOT / "medicine_condition_review.csv"
MATCHES_PATH = NZ_ROOT / "medicine_matches.csv"
DETAILS_PATH = NZ_ROOT / "medicine_match_details.csv"
CLASSIFICATIONS_PATH = NZ_ROOT / "classification_evidence.csv"
OUTPUT_ROOT = BACKEND_ROOT / "data" / "medicine_rag_v1_candidate"

OUTPUT_FILES = {
    "sources": "source_references.jsonl",
    "identities": "drug_identities.jsonl",
    "relations": "drug_condition_evidence.jsonl",
    "classifications": "nz_classification_evidence.jsonl",
    "products": "nz_product_evidence.jsonl",
    "documents": "rag_documents.jsonl",
}

TERMINAL_REPAIRS = {"disorde": "disorder", "feve": "fever", "shoulde": "shoulder"}


def normalize_name(value: str) -> str:
    value = unicodedata.normalize("NFC", html.unescape(value))
    return " ".join(value.split()).casefold()


def clean_condition_label(value: str) -> tuple[str | None, str]:
    label = " ".join(unicodedata.normalize("NFC", html.unescape(value)).split())
    if label.casefold().startswith("not listed / othe"):
        return None, "non_condition_placeholder"
    if len(label) < 3:
        return None, "too_short_to_interpret"
    if label[0].islower() and not label.startswith("von "):
        return None, "leading_character_scrape_fragment"
    lowered = label.casefold()
    for truncated, repaired in TERMINAL_REPAIRS.items():
        if lowered.endswith(truncated):
            return label[: -len(truncated)] + repaired.title(), f"repaired_terminal_{truncated}"
    return label, "unchanged"


def file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def stable_id(prefix: str, *values: str) -> str:
    payload = "\x1f".join(str(value) for value in values)
    return f"{prefix}-{sha256(payload.encode('utf-8')).hexdigest()[:20]}"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def json_list(value: str) -> list[str]:
    parsed = json.loads(value or "[]")
    return sorted({str(item).strip() for item in parsed if str(item).strip()}, key=str.casefold)


def source_from_record(*, source_type: SourceType, source_name: str, record: dict, fallback_file: str) -> SourceReference:
    source_file = str(record.get("source_file") or fallback_file).strip()
    location = str(record.get("source_location") or "").strip() or None
    snapshot = str(record.get("snapshot_date") or "").strip() or None
    source_id = stable_id("src", source_type.value, source_file, location or "", snapshot or "")
    return SourceReference(
        source_id=source_id,
        source_type=source_type,
        source_name=source_name,
        source_file=source_file,
        source_location=location,
        snapshot_date=snapshot,
    )


def infer_name_type(name: str, methods: list[str], canonical: list[str]) -> tuple[NameType, bool | None]:
    explicit_combo = bool(re.search(r"\s(?:/|\+)\s", name)) and len(canonical) > 1
    if explicit_combo:
        return NameType.COMBINATION, True
    if any("brand_exact" in method for method in methods):
        return NameType.BRAND, None
    if canonical and any("ingredient_exact" in method or "medsafe_synonym_exact" in method for method in methods):
        return NameType.INGREDIENT, False if len(canonical) == 1 else True
    return NameType.UNKNOWN, None


def build_page_content(relation: DrugConditionEvidence, identity: DrugIdentity) -> str:
    ingredient_text = ", ".join(identity.canonical_ingredients) or "unknown; do not infer from the medicine name"
    return "\n".join(
        [
            f"Retrieval topic: {relation.normalized_condition}.",
            f"Medicine candidate: {identity.source_drug_name}.",
            f"Canonical ingredient identity: {ingredient_text}.",
            f"Patient-reported condition association: {relation.normalized_condition}.",
            f"Unique review count: {relation.evidence_count}.",
            "Evidence type: patient-review association; not a clinically verified indication.",
        ]
    )


def build_outputs() -> tuple[dict[str, list[dict]], dict]:
    required = [RELATIONS_PATH, MATCHES_PATH, DETAILS_PATH, CLASSIFICATIONS_PATH]
    for path in required:
        if not path.exists():
            raise FileNotFoundError(path)
    checksums = {str(path.relative_to(BACKEND_ROOT)).replace("\\", "/"): file_sha256(path) for path in required}
    build_id = stable_id("build", SCHEMA_VERSION, *[f"{key}:{checksums[key]}" for key in sorted(checksums)])

    match_rows = read_csv(MATCHES_PATH)
    detail_rows = read_csv(DETAILS_PATH)
    classification_rows = read_csv(CLASSIFICATIONS_PATH)
    relation_rows = read_csv(RELATIONS_PATH)

    sources: dict[str, SourceReference] = {}
    dataset_source = SourceReference(
        source_id=stable_id("src", "dataset", str(RELATIONS_PATH.relative_to(BACKEND_ROOT))),
        source_type=SourceType.DATASET,
        source_name="UCI Drugs.com Drug Review Dataset",
        source_file=str(RELATIONS_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        sha256=checksums[str(RELATIONS_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/")],
    )
    sources[dataset_source.source_id] = dataset_source

    detail_ids: dict[str, list[str]] = defaultdict(list)
    for row in detail_rows:
        record = json.loads(row["matched_source_record"])
        method = row["match_method"].strip()
        source_type = SourceType.PHARMAC_SCHEDULE if method.startswith("pharmac_") else SourceType.MEDSAFE_CLASSIFICATION
        reference = source_from_record(
            source_type=source_type,
            source_name="PHARMAC Schedule" if source_type == SourceType.PHARMAC_SCHEDULE else "Medsafe Classification Database",
            record=record,
            fallback_file="unknown",
        )
        sources[reference.source_id] = reference
        detail_ids[normalize_name(row["medicine"])].append(reference.source_id)

    identities: dict[str, DrugIdentity] = {}
    for row in sorted(match_rows, key=lambda item: normalize_name(item["medicine"])):
        key = normalize_name(row["medicine"])
        raw_status = row["match_status"].strip()
        status = {
            "unique_exact_match": IdentityStatus.EXACT_UNIQUE,
            "ambiguous": IdentityStatus.AMBIGUOUS,
            "unmatched": IdentityStatus.UNMATCHED,
        }.get(raw_status, IdentityStatus.NOT_CHECKED)
        candidates = json_list(row["candidate_identities"])
        canonical = candidates if status == IdentityStatus.EXACT_UNIQUE else []
        methods = sorted(filter(None, row["match_methods"].split(";")), key=str.casefold)
        name_type, is_combination = infer_name_type(row["medicine"].strip(), methods, canonical)
        notes = sorted(filter(None, [row.get("reason", "").strip(), row.get("composition_status", "").strip()]), key=str.casefold)
        identity = DrugIdentity(
            drug_id=stable_id("drug", key),
            source_drug_name=row["medicine"].strip(),
            normalized_drug_name=key,
            name_type=name_type,
            canonical_ingredients=canonical,
            candidate_identities=candidates,
            is_combination=is_combination,
            identity_status=status,
            identity_match_methods=methods,
            identity_evidence_ids=sorted(set(detail_ids.get(key, []))),
            identity_notes=notes,
        )
        identities[key] = identity

    classifications: list[NZClassificationEvidence] = []
    classifications_by_drug: dict[str, list[str]] = defaultdict(list)
    classification_ids_seen: set[str] = set()
    for row in classification_rows:
        key = normalize_name(row["medicine"])
        identity = identities.get(key)
        if identity is None:
            raise ValueError(f"Classification references unknown medicine: {row['medicine']}")
        reference = source_from_record(
            source_type=SourceType.MEDSAFE_CLASSIFICATION,
            source_name="Medsafe Classification Database",
            record=row,
            fallback_file="medsafe_classification_2026-08.html",
        )
        sources[reference.source_id] = reference
        classification_id = stable_id(
            "class", identity.drug_id, row["ingredient"], row["classification"], row["conditions"],
            row["source_file"], row["source_location"],
        )
        evidence = NZClassificationEvidence(
            classification_id=classification_id,
            drug_id=identity.drug_id,
            ingredient=row["ingredient"].strip(),
            classification=row["classification"].strip(),
            conditions_text=row["conditions"].strip(),
            source_evidence_id=reference.source_id,
        )
        if classification_id in classification_ids_seen:
            raise ValueError(f"Duplicate classification_id: {classification_id}")
        classification_ids_seen.add(classification_id)
        classifications.append(evidence)
        classifications_by_drug[identity.drug_id].append(classification_id)

    relations: list[DrugConditionEvidence] = []
    documents: list[MedicineRAGDocument] = []
    relation_ids: set[str] = set()
    for row in relation_rows:
        key = normalize_name(row["medicine"])
        identity = identities.get(key)
        if identity is None:
            raise ValueError(f"Relation references unknown medicine: {row['medicine']}")
        normalized_condition, action = clean_condition_label(row["condition"])
        accepted = normalized_condition is not None
        retrieval_status = (
            RetrievalStatus.SEARCHABLE if accepted and identity.identity_status == IdentityStatus.EXACT_UNIQUE
            else RetrievalStatus.SEARCHABLE_WITH_WARNING if accepted
            else RetrievalStatus.EXCLUDED_DATA_QUALITY
        )
        warning_codes = []
        if identity.identity_status != IdentityStatus.EXACT_UNIQUE:
            warning_codes.append(f"identity_{identity.identity_status.value}")
        if not accepted:
            warning_codes.append(action)
        relation = DrugConditionEvidence(
            relation_id=row["pair_id"].strip(),
            drug_id=identity.drug_id,
            source_condition=row["condition"].strip(),
            normalized_condition=normalized_condition,
            condition_normalization_action=action,
            evidence_count=int(row["unique_review_count"]),
            source_row_count=int(row["source_rows"]),
            clinical_status=(ClinicalStatus.PATIENT_REPORTED_UNVERIFIED if accepted else ClinicalStatus.REJECTED),
            retrieval_status=retrieval_status,
            warning_codes=warning_codes,
            source_record_ids=[row["pair_id"].strip()],
            source_evidence_ids=[dataset_source.source_id],
        )
        if relation.relation_id in relation_ids:
            raise ValueError(f"Duplicate relation_id: {relation.relation_id}")
        relation_ids.add(relation.relation_id)
        relations.append(relation)
        if not accepted:
            continue
        classification_ids = sorted(set(classifications_by_drug.get(identity.drug_id, [])))
        classification_summary = (
            "unknown" if not classification_ids else
            "single_record" if len(classification_ids) == 1 else
            "requires_product_review"
        )
        metadata = MedicineRAGMetadata(
            document_id=f"rag-{relation.relation_id}",
            relation_id=relation.relation_id,
            drug_id=identity.drug_id,
            source_drug_name=identity.source_drug_name,
            normalized_condition=normalized_condition,
            canonical_ingredients=identity.canonical_ingredients,
            identity_status=identity.identity_status,
            is_combination=identity.is_combination,
            evidence_type=relation.evidence_type,
            evidence_count=relation.evidence_count,
            clinical_status=relation.clinical_status,
            classification_summary=classification_summary,
            classification_evidence_ids=classification_ids,
            nz_product_status=ProductStatus.NOT_CHECKED,
            retrieval_status=retrieval_status,
            warning_codes=warning_codes,
            source_dataset="UCI Drugs.com Drug Review Dataset",
            source_record_ids=relation.source_record_ids,
            build_id=build_id,
        )
        documents.append(MedicineRAGDocument(page_content=build_page_content(relation, identity), metadata=metadata))

    identities_list = sorted(identities.values(), key=lambda item: item.normalized_drug_name)
    relations.sort(key=lambda item: (item.source_condition.casefold(), item.relation_id))
    classifications.sort(key=lambda item: (item.drug_id, item.classification_id))
    documents.sort(key=lambda item: (item.metadata.normalized_condition.casefold(), item.metadata.source_drug_name.casefold(), item.metadata.relation_id))
    source_list = sorted(sources.values(), key=lambda item: item.source_id)

    involved_drugs = {item.metadata.drug_id for item in documents}
    source_ids = set(sources)
    drug_ids = {identity.drug_id for identity in identities_list}
    classification_ids = {item.classification_id for item in classifications}
    report = {
        "schema_version": SCHEMA_VERSION,
        "build_id": build_id,
        "purpose": "Deterministic candidate migration; no embeddings, LLM calls, or live-index replacement",
        "input_files": [{"path": key, "sha256": checksums[key]} for key in sorted(checksums)],
        "counts": {
            "source_references": len(source_list),
            "drug_identities": len(identities_list),
            "drug_condition_relations_total": len(relations),
            "rag_documents": len(documents),
            "rag_unique_medicines": len(involved_drugs),
            "excluded_data_quality_relations": sum(item.retrieval_status == RetrievalStatus.EXCLUDED_DATA_QUALITY for item in relations),
            "nz_classification_evidence": len(classifications),
            "nz_product_evidence": 0,
        },
        "identity_status_counts": dict(sorted(Counter(item.identity_status.value for item in identities_list).items())),
        "retrieval_status_counts": dict(sorted(Counter(item.retrieval_status.value for item in relations).items())),
        "clinical_status_counts": dict(sorted(Counter(item.clinical_status.value for item in relations).items())),
        "known_gaps": [
            "condition_aliases and symptom_terms remain empty until a sourced vocabulary is added",
            "patient-review associations are not clinically verified indications",
            "classification evidence is formulation-dependent and is not flattened to an OTC flag",
            "NZ retailer product evidence is runtime-only today and is not migrated as verified data",
            "unmatched and ambiguous identities remain searchable with warnings",
        ],
        "invariants": {
            "all_input_relations_preserved": len(relations) == len(relation_rows),
            "one_document_per_accepted_relation": len(documents) == sum(item.retrieval_status != RetrievalStatus.EXCLUDED_DATA_QUALITY for item in relations),
            "document_relation_references_valid": all(item.metadata.relation_id in relation_ids for item in documents),
            "document_drug_references_valid": all(item.metadata.drug_id in drug_ids for item in documents),
            "identity_source_references_valid": all(set(item.identity_evidence_ids) <= source_ids for item in identities_list),
            "classification_drug_references_valid": all(item.drug_id in drug_ids for item in classifications),
            "classification_source_references_valid": all(item.source_evidence_id in source_ids for item in classifications),
            "document_classification_references_valid": all(set(item.metadata.classification_evidence_ids) <= classification_ids for item in documents),
            "no_model_generated_verified_fields": True,
            "live_faiss_unchanged": True,
        },
    }
    outputs = {
        "sources": [item.model_dump(mode="json") for item in source_list],
        "identities": [item.model_dump(mode="json") for item in identities_list],
        "relations": [item.model_dump(mode="json") for item in relations],
        "classifications": [item.model_dump(mode="json") for item in classifications],
        "products": [],
        "documents": [item.model_dump(mode="json") for item in documents],
    }
    return outputs, report


def render_jsonl(rows: list[dict]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n" for row in rows)


def write_or_check(*, check: bool) -> dict:
    outputs, report = build_outputs()
    rendered = {key: render_jsonl(rows) for key, rows in outputs.items()}
    rendered_report = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if check:
        for key, filename in OUTPUT_FILES.items():
            path = OUTPUT_ROOT / filename
            if not path.exists() or path.read_text(encoding="utf-8") != rendered[key]:
                raise RuntimeError(f"Generated output is missing or stale: {path}")
        report_path = OUTPUT_ROOT / "migration_report.json"
        if not report_path.exists() or report_path.read_text(encoding="utf-8") != rendered_report:
            raise RuntimeError(f"Generated output is missing or stale: {report_path}")
    else:
        OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
        for key, filename in OUTPUT_FILES.items():
            (OUTPUT_ROOT / filename).write_text(rendered[key], encoding="utf-8", newline="\n")
        (OUTPUT_ROOT / "migration_report.json").write_text(rendered_report, encoding="utf-8", newline="\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Verify committed/generated files without rewriting them")
    args = parser.parse_args()
    print(json.dumps(write_or_check(check=args.check), ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
