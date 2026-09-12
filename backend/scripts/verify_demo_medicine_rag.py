"""Query and audit the locally built portfolio/demo medicine FAISS index."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings


BACKEND_ROOT = Path(__file__).resolve().parents[1]
INDEX_PATH = BACKEND_ROOT / "data" / "demo_medicine_rag" / "faiss_index"
CATALOG_PATH = BACKEND_ROOT / "data" / "demo_medicine_rag" / "frontend_medicine_catalog.json"
MODEL_PATH = BACKEND_ROOT / "data" / "models" / "all-MiniLM-L6-v2"


def load_index() -> FAISS:
    embeddings = HuggingFaceEmbeddings(
        model_name=str(MODEL_PATH),
        model_kwargs={"local_files_only": True},
    )
    return FAISS.load_local(str(INDEX_PATH), embeddings, allow_dangerous_deserialization=True)


def audit(index: FAISS) -> dict:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    documents = [
        index.docstore.search(index.index_to_docstore_id[position])
        for position in sorted(index.index_to_docstore_id)
    ]
    indexed_medicines = {document.metadata["medicine_name"] for document in documents}
    catalog_medicines = {item["medicine_name"] for item in catalog}
    return {
        "indexed_document_count": len(documents),
        "indexed_unique_medicine_count": len(indexed_medicines),
        "frontend_catalog_count": len(catalog),
        "medicine_sets_equal": indexed_medicines == catalog_medicines,
        "blank_medicine_count": sum(not name.strip() for name in indexed_medicines),
        "blank_condition_count": sum(not str(document.metadata["condition"]).strip() for document in documents),
    }


def search(index: FAISS, query: str, limit: int) -> list[dict]:
    return [
        {
            "medicine": document.metadata["medicine_name"],
            "condition": document.metadata["condition"],
            "unique_review_count": document.metadata["unique_review_count"],
            "evidence_status": document.metadata["evidence_status"],
            "distance": round(float(distance), 4),
        }
        for document, distance in index.similarity_search_with_score(query, k=limit)
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    index = load_index()
    print(json.dumps({"audit": audit(index), "query": args.query, "results": search(index, args.query, args.limit)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
