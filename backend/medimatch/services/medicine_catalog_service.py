"""Read-only access to the curated NZ medicine catalogue snapshot."""

import json
from functools import lru_cache
from pathlib import Path

from medimatch.schemas.medicine import MedicineCatalogItem


CATALOG_PATH = Path(__file__).resolve().parents[2] / "data" / "nz_medicine_catalog.json"
EVIDENCE_NOTICE = (
    "This catalogue shows New Zealand classification and funded-product metadata. "
    "It is not a prescribing recommendation; check the current product label and ask "
    "a pharmacist or clinician when unsure."
)


def _normalise_strings(values: object) -> list[str]:
    if not isinstance(values, list):
        return []
    return [value.strip() for value in values if isinstance(value, str) and value.strip()]


@lru_cache(maxsize=1)
def load_medicine_catalogue() -> tuple[MedicineCatalogItem, ...]:
    """Load and validate the local catalogue once per backend process."""
    raw_records = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw_records, list):
        raise ValueError("NZ medicine catalogue must contain a JSON list.")

    items: list[MedicineCatalogItem] = []
    for record in raw_records:
        if not isinstance(record, dict):
            continue
        ingredient = str(record.get("active_ingredient", "")).strip()
        classification = str(record.get("nz_classification", "")).strip()
        if not ingredient or not classification:
            continue
        items.append(
            MedicineCatalogItem(
                active_ingredient=ingredient,
                nz_classification=classification,
                classification_conditions=_normalise_strings(
                    record.get("classification_conditions")
                ),
                product_examples=_normalise_strings(
                    record.get("pharmac_product_examples")
                ),
                formulations=_normalise_strings(record.get("pharmac_formulations")),
                source_urls=_normalise_strings(record.get("source_urls")),
                last_verified=str(record.get("last_verified", "")).strip(),
            )
        )
    return tuple(sorted(items, key=lambda item: item.active_ingredient.casefold()))


def search_medicine_catalogue(query: str | None = None) -> list[MedicineCatalogItem]:
    """Search generic names, PHARMAC examples, formulations, and classification."""
    items = list(load_medicine_catalogue())
    term = (query or "").strip().casefold()
    if not term:
        return items

    def matches(item: MedicineCatalogItem) -> bool:
        searchable = [
            item.active_ingredient,
            item.nz_classification,
            *item.product_examples,
            *item.formulations,
        ]
        return any(term in value.casefold() for value in searchable)

    return [item for item in items if matches(item)]


def get_medicine(ingredient: str) -> MedicineCatalogItem | None:
    target = ingredient.strip().casefold()
    return next(
        (
            item
            for item in load_medicine_catalogue()
            if item.active_ingredient.casefold() == target
        ),
        None,
    )
