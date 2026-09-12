"""Build a portfolio/demo FAISS index from the cleaned UCI Drugs.com relations.

This script does not call an LLM and does not claim that patient-reported
medicine-condition relationships are clinically verified indications.
"""

from __future__ import annotations

import csv
from hashlib import sha256
import json
from pathlib import Path
from typing import Iterable


BACKEND_ROOT = Path(__file__).resolve().parents[1]
INPUT_ROOT = BACKEND_ROOT / "data" / "external" / "uci_drugs_com" / "cleaned"
PAIRS_PATH = INPUT_ROOT / "medicine_condition_pairs.csv"
REVIEWS_PATH = INPUT_ROOT / "medicine_condition_review.csv"
MODEL_PATH = BACKEND_ROOT / "data" / "models" / "all-MiniLM-L6-v2"
OUTPUT_ROOT = BACKEND_ROOT / "data" / "demo_medicine_rag"
INDEX_PATH = OUTPUT_ROOT / "faiss_index"
CATALOG_PATH = OUTPUT_ROOT / "frontend_medicine_catalog.json"
REPORT_PATH = OUTPUT_ROOT / "build_report.json"
EXCLUSIONS_PATH = OUTPUT_ROOT / "excluded_condition_labels.json"


TERMINAL_REPAIRS = {
    "disorde": "disorder",
    "feve": "fever",
    "shoulde": "shoulder",
}


def clean_condition_label(value: str) -> tuple[str | None, str]:
    """Apply only conservative, auditable fixes to known scrape truncation."""
    label = value.strip()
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


def load_cleaned_relations() -> tuple[list[dict], list[dict]]:
    required = {
        "pair_id",
        "medicine",
        "condition",
        "source_rows",
        "unique_review_count",
        "evidence_status",
        "rag_eligible",
    }
    with REVIEWS_PATH.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Missing review columns: {sorted(missing)}")
        rows = []
        excluded = []
        seen_pairs: set[tuple[str, str]] = set()
        for raw in reader:
            medicine = raw["medicine"].strip()
            raw_condition = raw["condition"].strip()
            condition, condition_action = clean_condition_label(raw_condition)
            if condition is None:
                excluded.append(
                    {
                        "pair_id": raw["pair_id"].strip(),
                        "medicine": medicine,
                        "condition": raw_condition,
                        "reason": condition_action,
                    }
                )
                continue
            key = (medicine.casefold(), condition.casefold())
            if not medicine or not condition:
                raise ValueError("Blank medicine or condition survived cleaning")
            if key in seen_pairs:
                raise ValueError(f"Duplicate cleaned relationship: {medicine} / {condition}")
            seen_pairs.add(key)
            rows.append(
                {
                    "pair_id": raw["pair_id"].strip(),
                    "medicine": medicine,
                    "condition": condition,
                    "original_condition": raw_condition,
                    "condition_cleaning_action": condition_action,
                    "source_rows": int(raw["source_rows"]),
                    "unique_review_count": int(raw["unique_review_count"]),
                    "evidence_status": raw["evidence_status"].strip(),
                    "clinical_verified": False,
                }
            )

    with PAIRS_PATH.open("r", encoding="utf-8-sig", newline="") as handle:
        pair_rows = list(csv.DictReader(handle))
    compact_pairs = {
        (row["medicine"].strip().casefold(), row["condition"].strip().casefold())
        for row in pair_rows
    }
    accepted_original_pairs = {
        (row["medicine"].casefold(), row["original_condition"].casefold()) for row in rows
    }
    excluded_original_pairs = {
        (row["medicine"].casefold(), row["condition"].casefold()) for row in excluded
    }
    if compact_pairs != accepted_original_pairs | excluded_original_pairs:
        raise ValueError("The compact pair file and review summary contain different relationships")

    return sorted(
        rows,
        key=lambda row: (
            -row["unique_review_count"],
            row["medicine"].casefold(),
            row["condition"].casefold(),
        ),
    ), sorted(excluded, key=lambda row: (row["condition"].casefold(), row["medicine"].casefold()))


def build_frontend_catalog(relations: Iterable[dict]) -> list[dict]:
    medicines: dict[str, dict] = {}
    for row in relations:
        key = row["medicine"].casefold()
        item = medicines.setdefault(
            key,
            {
                "medicine_name": row["medicine"],
                "conditions": set(),
                "relationship_count": 0,
                "unique_review_count": 0,
                "source": "UCI Drugs.com Drug Review Dataset",
                "evidence_status": "patient_reported_unverified",
                "clinical_verified": False,
                "usage_scope": "portfolio_demo_information_retrieval",
            },
        )
        item["conditions"].add(row["condition"])
        item["relationship_count"] += 1
        item["unique_review_count"] += row["unique_review_count"]

    catalog = []
    for item in medicines.values():
        catalog.append({**item, "conditions": sorted(item["conditions"], key=str.casefold)})
    return sorted(catalog, key=lambda item: item["medicine_name"].casefold())


def build_documents(relations: Iterable[dict]):
    from langchain_core.documents import Document

    return [
        Document(
            id=f"uci-drugs-com-{row['pair_id']}",
            page_content=(
                f"Medicine candidate: {row['medicine']}\n"
                f"Patient-reported condition: {row['condition']}\n"
                f"Unique review evidence count: {row['unique_review_count']}\n"
                "Evidence status: patient-reported and not clinically verified."
            ),
            metadata={
                "pair_id": row["pair_id"],
                "medicine_name": row["medicine"],
                "condition": row["condition"],
                "original_condition": row["original_condition"],
                "condition_cleaning_action": row["condition_cleaning_action"],
                "treats": row["condition"],
                "composition": row["medicine"],
                "composition_basis": "dataset_medicine_search_name_not_verified_ingredient",
                "side_effects": (
                    "This patient-review dataset does not provide verified cautions. "
                    "Read the exact product label and ask a pharmacist or clinician."
                ),
                "nz_search_query": row["medicine"],
                "source_rows": row["source_rows"],
                "unique_review_count": row["unique_review_count"],
                "source": "UCI Drugs.com Drug Review Dataset",
                "evidence_status": row["evidence_status"],
                "clinical_verified": False,
                "usage_scope": "portfolio_demo_information_retrieval",
            },
        )
        for row in relations
    ]


def run() -> dict:
    from langchain_community.vectorstores import FAISS
    from langchain_huggingface import HuggingFaceEmbeddings

    for path in (PAIRS_PATH, REVIEWS_PATH, MODEL_PATH):
        if not path.exists():
            raise FileNotFoundError(path)

    relations, exclusions = load_cleaned_relations()
    catalog = build_frontend_catalog(relations)
    documents = build_documents(relations)
    embeddings = HuggingFaceEmbeddings(
        model_name=str(MODEL_PATH),
        model_kwargs={"local_files_only": True},
    )
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    FAISS.from_documents(documents, embeddings).save_local(str(INDEX_PATH))
    CATALOG_PATH.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    EXCLUSIONS_PATH.write_text(
        json.dumps(exclusions, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    report = {
        "purpose": "Portfolio/demo medicine-condition RAG; not clinical validation",
        "relationship_count": len(relations),
        "indexed_document_count": len(documents),
        "unique_medicine_count": len(catalog),
        "unique_condition_count": len({row["condition"].casefold() for row in relations}),
        "excluded_relationship_count": len(exclusions),
        "repaired_relationship_count": sum(
            row["condition_cleaning_action"] != "unchanged" for row in relations
        ),
        "excluded_unique_condition_count": len({row["condition"].casefold() for row in exclusions}),
        "total_unique_review_evidence": sum(row["unique_review_count"] for row in relations),
        "index_path": str(INDEX_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        "frontend_catalog_path": str(CATALOG_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        "condition_exclusions_path": str(EXCLUSIONS_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        "embedding_model_path": str(MODEL_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        "input_files": [
            {"path": str(PAIRS_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"), "sha256": file_sha256(PAIRS_PATH)},
            {"path": str(REVIEWS_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"), "sha256": file_sha256(REVIEWS_PATH)},
        ],
        "invariants": {
            "compact_pairs_equal_review_summary_pairs": True,
            "one_index_document_per_cleaned_relationship": len(documents) == len(relations),
            "frontend_catalog_uses_only_indexed_medicines": True,
            "clinical_verified": False,
        },
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
