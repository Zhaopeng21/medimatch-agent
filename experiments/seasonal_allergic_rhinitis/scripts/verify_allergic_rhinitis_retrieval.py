"""Print candidate RAG text and citations for local human inspection."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from medimatch.ai.rag.document_retriever import retrieve_evidence


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--topic", default="seasonal_allergic_rhinitis")
    parser.add_argument("--medicine", choices=("cetirizine", "loratadine"))
    parser.add_argument("--section")
    parser.add_argument("--limit", type=int, default=4)
    args = parser.parse_args()
    results = retrieve_evidence(
        args.query,
        topic=args.topic,
        medicine=args.medicine,
        section=args.section,
        limit=args.limit,
    )
    for index, item in enumerate(results, start=1):
        print(f"\n[{index}] {item.title} — {item.section} ({item.location})")
        print(item.text)
        print(f"Source: {item.source_url} | date: {item.document_date} | chunk: {item.chunk_id}")
    if not results:
        raise SystemExit("No matching candidate evidence was found.")


if __name__ == "__main__":
    main()
