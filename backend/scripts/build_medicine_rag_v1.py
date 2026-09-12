"""Build an isolated FAISS candidate index from Medicine RAG Schema v1.

The migration step owns cleaning and evidence modelling. This script only
validates the migrated JSONL, creates embeddings, and writes an independent
candidate index. It never replaces the live medicine index.
"""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from typing import Iterable

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from medimatch.ai.rag.knowledge_schema import MedicineRAGDocument


INPUT_ROOT = BACKEND_ROOT / "data" / "medicine_rag_v1_candidate"
DOCUMENTS_PATH = INPUT_ROOT / "rag_documents.jsonl"
MIGRATION_REPORT_PATH = INPUT_ROOT / "migration_report.json"
MODEL_PATH = BACKEND_ROOT / "data" / "models" / "all-MiniLM-L6-v2"
INDEX_PATH = INPUT_ROOT / "faiss_index"
REPORT_PATH = INPUT_ROOT / "faiss_build_report.json"


def file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_documents() -> list[MedicineRAGDocument]:
    documents: list[MedicineRAGDocument] = []
    seen_ids: set[str] = set()
    with DOCUMENTS_PATH.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                document = MedicineRAGDocument.model_validate_json(line)
            except Exception as error:
                raise ValueError(f"Invalid RAG document at line {line_number}: {error}") from error
            document_id = document.metadata.document_id
            if document_id in seen_ids:
                raise ValueError(f"Duplicate document_id: {document_id}")
            seen_ids.add(document_id)
            documents.append(document)
    if not documents:
        raise ValueError("No RAG documents found")
    return documents


def langchain_documents(records: Iterable[MedicineRAGDocument]):
    from langchain_core.documents import Document

    result = []
    for record in records:
        metadata = record.metadata.model_dump(mode="json")
        # Compatibility aliases let the existing runtime retriever inspect a
        # candidate index without discarding the richer v1 metadata.
        metadata.update(
            {
                "medicine_name": record.metadata.source_drug_name,
                "treats": record.metadata.normalized_condition,
                "composition": ", ".join(record.metadata.canonical_ingredients),
                "composition_basis": (
                    "nz_exact_identity_match"
                    if record.metadata.identity_status.value == "exact_unique"
                    else "identity_unverified"
                ),
                "side_effects": "Not supplied by this patient-review association.",
                "evidence_status": record.metadata.clinical_status.value,
                "unique_review_count": record.metadata.evidence_count,
                "source": record.metadata.source_dataset,
                "pair_id": record.metadata.relation_id,
                "risk_category": "unknown",
            }
        )
        result.append(
            Document(
                id=record.metadata.document_id,
                page_content=record.page_content,
                metadata=metadata,
            )
        )
    return result


def validate_inputs(records: list[MedicineRAGDocument]) -> dict:
    migration_report = json.loads(MIGRATION_REPORT_PATH.read_text(encoding="utf-8"))
    expected = int(migration_report["counts"]["rag_documents"])
    build_ids = {record.metadata.build_id for record in records}
    if len(records) != expected:
        raise ValueError(f"Document count mismatch: expected {expected}, got {len(records)}")
    if build_ids != {migration_report["build_id"]}:
        raise ValueError("Document build_id does not match migration_report.json")
    if any(record.metadata.retrieval_status.value == "excluded_data_quality" for record in records):
        raise ValueError("Excluded data-quality records must not enter the vector index")
    return migration_report


def build_report(records: list[MedicineRAGDocument], migration_report: dict) -> dict:
    identity_counts = Counter(record.metadata.identity_status.value for record in records)
    clinical_counts = Counter(record.metadata.clinical_status.value for record in records)
    retrieval_counts = Counter(record.metadata.retrieval_status.value for record in records)
    return {
        "purpose": "Candidate FAISS index built from Medicine RAG Knowledge Schema v1",
        "schema_version": "1.0",
        "build_id": migration_report["build_id"],
        "document_count": len(records),
        "unique_document_count": len({record.metadata.document_id for record in records}),
        "unique_relation_count": len({record.metadata.relation_id for record in records}),
        "unique_medicine_count": len({record.metadata.drug_id for record in records}),
        "unique_condition_count": len({record.metadata.normalized_condition.casefold() for record in records}),
        "document_identity_status_counts": dict(sorted(identity_counts.items())),
        "clinical_status_counts": dict(sorted(clinical_counts.items())),
        "retrieval_status_counts": dict(sorted(retrieval_counts.items())),
        "input": {
            "path": str(DOCUMENTS_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
            "sha256": file_sha256(DOCUMENTS_PATH),
        },
        "embedding_model_path": str(MODEL_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        "index_path": str(INDEX_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        "live_index_replaced": False,
        "known_limitations": [
            "Patient-review associations are not clinically verified indications.",
            "Condition aliases and symptom terms are not populated yet.",
            "New Zealand retailer product evidence is not part of this index yet.",
        ],
    }


def run(*, check_only: bool = False) -> dict:
    for path in (DOCUMENTS_PATH, MIGRATION_REPORT_PATH, MODEL_PATH):
        if not path.exists():
            raise FileNotFoundError(path)
    records = load_documents()
    migration_report = validate_inputs(records)
    report = build_report(records, migration_report)
    if check_only:
        return {**report, "check_only": True}

    from langchain_community.vectorstores import FAISS
    from langchain_huggingface import HuggingFaceEmbeddings

    staging_path = INPUT_ROOT / ".faiss_index_building"
    if staging_path.exists():
        shutil.rmtree(staging_path)
    embeddings = HuggingFaceEmbeddings(
        model_name=str(MODEL_PATH),
        model_kwargs={"local_files_only": True},
    )
    FAISS.from_documents(langchain_documents(records), embeddings).save_local(str(staging_path))

    # The live index is elsewhere. Replacing this exact candidate directory is
    # safe and makes repeated local builds deterministic from the same input.
    if INDEX_PATH.exists():
        shutil.rmtree(INDEX_PATH)
    staging_path.replace(INDEX_PATH)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Validate inputs without embedding")
    args = parser.parse_args()
    print(json.dumps(run(check_only=args.check), ensure_ascii=False, indent=2))
