"""Download, parse and index the first evidence-backed MediMatch scenario.

The script is intentionally deterministic and does not call an LLM. Raw third-party
documents and generated chunks live under data/external and are not the production
medicine index.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from typing import Iterable
from zoneinfo import ZoneInfo

import requests


BACKEND_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = BACKEND_ROOT / "data" / "seasonal_allergic_rhinitis" / "source_registry.json"
WORK_ROOT = BACKEND_ROOT / "data" / "external" / "seasonal_allergic_rhinitis"
RAW_ROOT = WORK_ROOT / "raw"
PROCESSED_ROOT = WORK_ROOT / "processed"
CHUNKS_PATH = PROCESSED_ROOT / "knowledge_chunks.json"
MANIFEST_PATH = PROCESSED_ROOT / "source_manifest.json"
REPORT_PATH = PROCESSED_ROOT / "preparation_report.json"
VECTOR_PATH = BACKEND_ROOT / "data" / "allergic_rhinitis_faiss_candidate"
PRODUCTION_MEDICINE_VECTOR_PATH = BACKEND_ROOT / "data" / "nz_medicine_faiss"
CANDIDATE_MEDICINE_VECTOR_PATH = BACKEND_ROOT / "data" / "nz_medicine_faiss_candidate"
MODEL_EXPORT_PATH = BACKEND_ROOT / "data" / "models" / "all-MiniLM-L6-v2"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def normalise_text(value: str) -> str:
    value = unescape(value).replace("\u00a0", " ").replace("\u00ad", "")
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n[ \t]+", "\n", value)
    return re.sub(r"\n{3,}", "\n\n", value).strip()


class GuidanceHTMLParser(HTMLParser):
    """Keep headings and prose while excluding navigation and executable content."""

    BLOCKS = {"h1", "h2", "h3", "h4", "p", "li"}
    SKIP = {"script", "style", "nav", "footer", "svg", "noscript"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.current_tag: str | None = None
        self.buffer: list[str] = []
        self.blocks: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in self.SKIP:
            self.skip_depth += 1
        elif not self.skip_depth and tag in self.BLOCKS:
            self.current_tag = tag
            self.buffer = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1
        elif not self.skip_depth and tag == self.current_tag:
            text = normalise_text("".join(self.buffer))
            if text:
                self.blocks.append((tag, text))
            self.current_tag = None
            self.buffer = []

    def handle_data(self, data: str) -> None:
        if not self.skip_depth and self.current_tag:
            self.buffer.append(data)


class ClassificationTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_listing = False
        self.in_cell = False
        self.cell: list[str] = []
        self.row: list[str] = []
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag, attrs) -> None:
        if tag == "table" and dict(attrs).get("class") == "Listing":
            self.in_listing = True
        elif self.in_listing and tag == "tr":
            self.row = []
        elif self.in_listing and tag in {"td", "th"}:
            self.in_cell = True
            self.cell = []

    def handle_endtag(self, tag) -> None:
        if self.in_listing and tag in {"td", "th"}:
            self.row.append(normalise_text("".join(self.cell)))
            self.in_cell = False
        elif self.in_listing and tag == "tr" and len(self.row) == 3:
            self.rows.append(self.row)
        elif tag == "table" and self.in_listing:
            self.in_listing = False

    def handle_data(self, data) -> None:
        if self.in_cell:
            self.cell.append(data)


def _stable_chunk(source: dict, section: str, text: str, location: str) -> dict:
    identity = "|".join((source["document_id"], section, location, text))
    return {
        "chunk_id": f"sar-{sha256(identity.encode('utf-8')).hexdigest()[:16]}",
        "document_id": source["document_id"],
        "title": source["title"],
        "section": section,
        "location": location,
        "text": text,
        "topic": source["topic"],
        "medicine": source.get("medicine", ""),
        "document_type": source["document_type"],
        "source_url": source["url"],
        "document_date": source.get("document_date", "unknown"),
        "version": source.get("version", "unknown"),
    }


def parse_guidance_html(source: dict, raw: bytes) -> tuple[list[dict], list[str]]:
    parser = GuidanceHTMLParser()
    parser.feed(raw.decode("utf-8", errors="replace"))
    section = source["title"]
    paragraphs: list[str] = []
    chunks: list[dict] = []
    seen: set[str] = set()

    def flush() -> None:
        nonlocal paragraphs
        text = normalise_text("\n".join(paragraphs))
        paragraphs = []
        if len(text) < 40 or text in seen:
            return
        seen.add(text)
        chunks.append(_stable_chunk(source, section, text, f"heading:{section}"))

    for tag, text in parser.blocks:
        if tag.startswith("h"):
            flush()
            section = text
        elif section not in {"Brochures", "More information", "References", "Free helplines"} and not any(
            noise in text for noise in ("Scan the QR code", "Image credit:", "QR Code")
        ):
            paragraphs.append(text)
    flush()
    issues = [] if chunks else ["No usable guidance sections were parsed"]
    return chunks, issues


PDF_SECTION = re.compile(
    r"(?m)^(?P<number>(?:10|[1-9])(?:\.[1-9])?)\s+(?P<title>[A-Z][^\n]{2,100})$"
)


def _clean_pdf_page(text: str, page_number: int) -> str:
    lines = []
    for raw_line in text.replace("\r", "\n").splitlines():
        line = normalise_text(raw_line)
        if not line:
            continue
        if re.fullmatch(r"(?:Page\s+)?\d+(?:\s+of\s+\d+)?", line, re.I):
            continue
        if re.fullmatch(r"Version\s+[\d.]+\s+\d+", line, re.I):
            continue
        if line.upper() in {"NEW ZEALAND DATA SHEET", "NEW ZEALAND CONSUMER MEDICINE INFORMATION"}:
            continue
        lines.append(line)
    return normalise_text("\n".join(lines))


def parse_pdf(source: dict, path: Path) -> tuple[list[dict], list[str]]:
    from pypdf import PdfReader

    chunks: list[dict] = []
    issues: list[str] = []
    reader = PdfReader(str(path))
    if source["document_type"] == "cmi":
        for page_index, page in enumerate(reader.pages):
            try:
                text = _clean_pdf_page(page.extract_text() or "", page_index + 1)
            except Exception as error:
                issues.append(f"page {page_index + 1}: {type(error).__name__}")
                continue
            if len(text) < 40:
                issues.append(f"page {page_index + 1}: no usable text")
                continue
            chunks.append(_stable_chunk(source, f"CMI page {page_index + 1}", text, f"page:{page_index + 1}"))
        return chunks, issues

    current_section = "Document context"
    current_start_page = 1
    current_end_page = 1
    current_parts: list[str] = []

    def flush_section() -> None:
        nonlocal current_parts
        text = normalise_text("\n".join(current_parts))
        current_parts = []
        if len(text) < 40:
            return
        location = f"page:{current_start_page}" if current_start_page == current_end_page else f"pages:{current_start_page}-{current_end_page}"
        chunks.append(_stable_chunk(source, current_section, text, location))

    for page_index, page in enumerate(reader.pages):
        try:
            text = _clean_pdf_page(page.extract_text() or "", page_index + 1)
        except Exception as error:  # malformed PDF pages must be visible in the report
            issues.append(f"page {page_index + 1}: {type(error).__name__}")
            continue
        if len(text) < 40:
            issues.append(f"page {page_index + 1}: no usable text")
            continue
        matches = list(PDF_SECTION.finditer(text))
        if not matches:
            current_parts.append(text)
            current_end_page = page_index + 1
            continue
        if matches[0].start() > 0:
            preamble = normalise_text(text[: matches[0].start()])
            if len(preamble) >= 40:
                current_parts.append(preamble)
                current_end_page = page_index + 1
        for position, match in enumerate(matches):
            flush_section()
            end = matches[position + 1].start() if position + 1 < len(matches) else len(text)
            current_section = f"{match.group('number')} {match.group('title')}"
            current_start_page = page_index + 1
            current_end_page = page_index + 1
            section_text = normalise_text(text[match.start():end])
            if len(section_text) >= 40:
                current_parts.append(section_text)
    flush_section()
    if not chunks and not issues:
        issues.append("No usable PDF text was parsed")
    return chunks, issues


def parse_classification(source: dict, raw: bytes) -> tuple[list[dict], list[str]]:
    parser = ClassificationTableParser()
    # The saved Medsafe page declares UTF-8 but the snapshot is Windows-1252.
    parser.feed(raw.decode("cp1252", errors="replace"))
    chunks = []
    for ingredient, conditions, classification in parser.rows:
        key = ingredient.casefold().strip()
        if key not in {"cetirizine", "loratadine"}:
            continue
        text = f"Ingredient: {ingredient}\nClassification: {classification}\nConditions: {conditions or 'No condition text supplied'}"
        item_source = {**source, "medicine": key}
        chunks.append(_stable_chunk(item_source, f"{ingredient} — {classification}", text, "classification-table-row"))
    return chunks, ([] if chunks else ["Cetirizine and loratadine classification rows were not found"])


def _raw_filename(source: dict) -> str:
    suffix = ".html" if source["format"] in {"html", "local_html"} else ".pdf"
    return f"{source['document_id']}{suffix}"


def obtain_source(source: dict, refresh: bool) -> tuple[Path, bytes]:
    if source["format"] == "local_html":
        path = BACKEND_ROOT / source["local_path"]
        return path, path.read_bytes()
    path = RAW_ROOT / _raw_filename(source)
    if refresh or not path.exists():
        response = requests.get(
            source["url"],
            timeout=(10, 45),
            headers={"User-Agent": "MediMatch educational RAG source collector/1.0"},
        )
        response.raise_for_status()
        path.write_bytes(response.content)
    return path, path.read_bytes()


def build_index(chunks: Iterable[dict]):
    from langchain_community.vectorstores import FAISS
    from langchain_core.documents import Document
    from langchain_huggingface import HuggingFaceEmbeddings

    documents = [
        Document(
            page_content=item["text"],
            metadata={key: str(value) for key, value in item.items() if key != "text"},
        )
        for item in chunks
    ]
    if not documents:
        raise RuntimeError("No chunks are available for indexing")
    if MODEL_EXPORT_PATH.exists():
        embeddings = HuggingFaceEmbeddings(
            model_name=str(MODEL_EXPORT_PATH),
            model_kwargs={"local_files_only": True},
        )
    else:
        embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)
    FAISS.from_documents(documents, embeddings).save_local(str(VECTOR_PATH))
    # Export regular model files beside the index. Docker can copy these files
    # directly instead of downloading a second platform-specific cache.
    MODEL_EXPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    embeddings._client.save_pretrained(str(MODEL_EXPORT_PATH))
    return embeddings


def build_enriched_medicine_index(embeddings) -> dict:
    """Copy the original medicine corpus and replace only verified hay-fever records.

    The schema remains compatible with the existing medicine retriever, so this
    changes RAG data without changing the LangGraph triage or tool-routing flow.
    """
    from langchain_community.vectorstores import FAISS
    from langchain_core.documents import Document

    original = FAISS.load_local(
        str(PRODUCTION_MEDICINE_VECTOR_PATH),
        embeddings,
        allow_dangerous_deserialization=True,
    )
    original_documents = [
        original.docstore.search(original.index_to_docstore_id[position])
        for position in sorted(original.index_to_docstore_id)
    ]
    preserved = [
        Document(page_content=document.page_content, metadata=dict(document.metadata))
        for document in original_documents
        if isinstance(document, Document)
        and str(document.metadata.get("medicine_name", "")).casefold()
        not in {"cetirizine", "loratadine"}
    ]

    verified = [
        Document(
            page_content=(
                "Ingredient: Cetirizine. Verified NZ indication: relief of symptoms associated "
                "with seasonal allergic rhinitis (hay fever), including sneezing, rhinorrhea, "
                "nasal itching, ocular itching and tearing. Classification evidence is conditional: "
                "General Sale only for divided solid oral dosage forms containing 10 mg or less of "
                "cetirizine hydrochloride per dose form, for seasonal allergic rhinitis, in the "
                "manufacturer's original pack containing no more than 5 days' supply."
            ),
            metadata={
                "medicine_name": "Cetirizine",
                "treats": "Relief of symptoms associated with seasonal allergic rhinitis (hay fever)",
                "composition": "Cetirizine",
                "side_effects": (
                    "Use the exact NZ product information. Take care with driving and alcohol; "
                    "the data sheet also identifies precautions for patients at risk of convulsions."
                ),
                "nz_search_query": "cetirizine",
                "evidence_status": "verified_nz_document",
                "source_title": "Zista 10 mg tablets New Zealand Data Sheet",
                "source_url": "https://www.medsafe.govt.nz/profs/Datasheet/z/Zistatab.pdf",
                "source_section": "4.1 Therapeutic indications; 4.4; 4.7",
                "source_document_date": "2018-06-05",
                "classification_source_url": "https://www.medsafe.govt.nz/profs/class/classintro.asp",
            },
        ),
        Document(
            page_content=(
                "Ingredient: Loratadine. Verified NZ indication: relief of symptoms associated "
                "with seasonal and perennial allergic rhinitis, including sneezing, nasal discharge "
                "and itching, and ocular itching and burning. Classification evidence is conditional: "
                "General Sale only for divided solid oral dosage forms containing 10 mg or less per "
                "dose form, for seasonal allergic rhinitis, in the manufacturer's original pack "
                "containing no more than 10 days' supply."
            ),
            metadata={
                "medicine_name": "Loratadine",
                "treats": "Relief of symptoms associated with seasonal allergic rhinitis (hay fever)",
                "composition": "Loratadine",
                "side_effects": (
                    "Use the exact NZ product information. The data sheet identifies liver, "
                    "pregnancy/breastfeeding and rare drowsiness precautions."
                ),
                "nz_search_query": "loratadine",
                "evidence_status": "verified_nz_document",
                "source_title": "Lora-Tabs Allergy & Hayfever 10 mg New Zealand Data Sheet",
                "source_url": "https://www.medsafe.govt.nz/profs/datasheet/l/LoratabsAllergyAndHayfevertab.pdf",
                "source_section": "4.1 Therapeutic indications; 4.4; 4.6; 4.7",
                "source_document_date": "2024-11-05",
                "classification_source_url": "https://www.medsafe.govt.nz/profs/class/classintro.asp",
            },
        ),
    ]
    combined = sorted(
        [*preserved, *verified],
        key=lambda document: str(document.metadata.get("medicine_name", "")).casefold(),
    )
    FAISS.from_documents(combined, embeddings).save_local(str(CANDIDATE_MEDICINE_VECTOR_PATH))
    return {
        "original_count": len(original_documents),
        "preserved_count": len(preserved),
        "verified_replacement_count": len(verified),
        "candidate_count": len(combined),
    }


def run(*, refresh: bool, skip_index: bool) -> dict:
    RAW_ROOT.mkdir(parents=True, exist_ok=True)
    PROCESSED_ROOT.mkdir(parents=True, exist_ok=True)
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    acquired_at = datetime.now(ZoneInfo("Pacific/Auckland")).isoformat(timespec="seconds")
    manifest = {"scenario": registry["scenario"], "acquired_at": acquired_at, "sources": []}
    all_chunks: list[dict] = []
    issues: list[dict] = []

    for source in registry["sources"]:
        path, raw = obtain_source(source, refresh)
        if source["format"] == "html":
            chunks, source_issues = parse_guidance_html(source, raw)
        elif source["format"] == "pdf":
            chunks, source_issues = parse_pdf(source, path)
        else:
            chunks, source_issues = parse_classification(source, raw)
        all_chunks.extend(chunks)
        manifest["sources"].append(
            {
                **source,
                "retrieved_at": acquired_at,
                "sha256": sha256(raw).hexdigest(),
                "byte_count": len(raw),
                "chunk_count": len(chunks),
                "stored_path": str(path.relative_to(BACKEND_ROOT)).replace("\\", "/"),
            }
        )
        if source_issues:
            issues.append({"document_id": source["document_id"], "issues": source_issues})

    all_chunks.sort(key=lambda item: (item["document_id"], item["location"], item["section"], item["chunk_id"]))
    CHUNKS_PATH.write_text(json.dumps(all_chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    medicine_index_report = None
    if not skip_index:
        embeddings = build_index(all_chunks)
        medicine_index_report = build_enriched_medicine_index(embeddings)
    report = {
        "scenario": registry["scenario"],
        "document_count": len(manifest["sources"]),
        "chunk_count": len(all_chunks),
        "documents_with_parse_issues": len(issues),
        "parse_issues": issues,
        "embedding_model": EMBEDDING_MODEL,
        "candidate_index": str(VECTOR_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        "medicine_candidate_index": str(CANDIDATE_MEDICINE_VECTOR_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        "medicine_candidate_index_report": medicine_index_report,
        "embedding_model_export": str(MODEL_EXPORT_PATH.relative_to(BACKEND_ROOT)).replace("\\", "/"),
        "production_index_unchanged": "data/nz_medicine_faiss",
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true", help="Download remote sources again")
    parser.add_argument("--skip-index", action="store_true", help="Parse only, without embedding")
    args = parser.parse_args()
    print(json.dumps(run(refresh=args.refresh, skip_index=args.skip_index), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
