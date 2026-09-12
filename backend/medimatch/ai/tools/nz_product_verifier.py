"""Read public CW NZ search results and product evidence; never infer stock.

The search endpoint/field layout was inspected on 2026-09-09. This is the
website's public interface, not a guaranteed supported API. Failure is explicit.
Only medicine names are sent; patient conversations are never sent to the shop.
"""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from html.parser import HTMLParser
import re
from threading import Lock
from time import monotonic
from urllib.parse import urljoin, urlparse

import requests


ORIGIN = "https://www.chemistwarehouse.co.nz"
SEARCH = ORIGIN + "/searchapiv2/search"
_cache: dict[str, tuple[float, object]] = {}
_lock = Lock()


class ProductLookupError(RuntimeError):
    pass


def _cached(key, loader):
    now = monotonic()
    with _lock:
        saved = _cache.get(key)
        if saved and now - saved[0] < 1800:
            return saved[1]
    value = loader()
    with _lock:
        if len(_cache) >= 256:
            _cache.pop(next(iter(_cache)))
        _cache[key] = (monotonic(), value)
    return value


def _get(url, *, params=None):
    # Product URLs come only from the retailer's response, never from the model.
    with requests.get(url, params=params, timeout=(3, 5), allow_redirects=False,
                      headers={"User-Agent": "MediMatch-learning-project/1.0"}, stream=True) as response:
        response.raise_for_status()
        if response.is_redirect:
            raise ProductLookupError("redirect_unverified")
        data = bytearray()
        started = monotonic()
        for chunk in response.iter_content(32768):
            data.extend(chunk)
            if len(data) > 3_000_000 or monotonic() - started > 8:
                raise ProductLookupError("response_limit")
        return bytes(data).decode("utf-8-sig", errors="replace")


@dataclass(frozen=True)
class ProductEvidence:
    product_id: str
    title: str
    url: str
    ingredients: str
    warnings: str
    uses: str
    fetched_at: str
    sha256: str

    def as_dict(self):
        return asdict(self)


class _Sections(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.heading = None
        self.heading_text = []
        self.section = None
        self.sections: dict[str, list[str]] = {}
        self.title = ""

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip += 1
        if not self.skip and tag in {"h1", "h2"}:
            self.heading = tag
            self.heading_text = []
            self.section = None

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.skip = max(0, self.skip - 1)
        if self.heading == tag:
            label = " ".join(self.heading_text).strip()
            if tag == "h1":
                self.title = label or self.title
            elif label.casefold() in {"ingredients", "warnings", "general information"}:
                self.section = label.casefold()
                self.sections.setdefault(self.section, [])
            self.heading = None

    def handle_data(self, text):
        if self.skip or not text.strip():
            return
        if self.heading:
            self.heading_text.append(text.strip())
        elif self.section:
            self.sections[self.section].append(text.strip())


def _read_product(url, title):
    raw = _get(url)
    parser = _Sections()
    parser.feed(raw)
    fields = {key: " ".join(value) for key, value in parser.sections.items()}
    # Do not silently cut off limitations or accept a generic shell page.
    if not parser.title or not fields.get("ingredients"):
        raise ProductLookupError("product_sections_missing")
    if sum(len(value) for value in fields.values()) > 10000:
        raise ProductLookupError("product_sections_too_long")
    return ProductEvidence(
        product_id=sha256(url.encode()).hexdigest()[:16], title=parser.title or title,
        url=url, ingredients=fields["ingredients"], warnings=fields.get("warnings", ""),
        uses=fields.get("general information", ""),
        fetched_at=datetime.now(UTC).isoformat(), sha256=sha256(raw.encode()).hexdigest(),
    )


def find_products(search_term: str, limit: int = 2) -> tuple[list[ProductEvidence], str]:
    """Bounded lookup; returns evidence plus an explicit lookup status."""
    import json

    term = search_term.strip()
    if not re.fullmatch(r"[\w\s/+().%-]{2,100}", term):
        return [], "invalid_search_term"

    def load_search():
        payload = json.loads(_get(SEARCH, params={
            "identifier": "nz", "fh_location": f"//catalog01/en_AU/categories<{{catalog01_chemnz}}/$s={term}",
            "fh_start_index": 0, "fh_view_size": 6,
        }))
        universe = payload["universes"]["universe"][0]
        section = universe["items-section"]
        return section.get("items", {}).get("item", [])

    try:
        items = _cached("search:" + term.casefold(), load_search)
        products = []
        failed = False
        attempts = 0
        for item in items:
            attrs = {a["name"]: " ".join(str(v.get("value", "")) for v in a.get("value", [])) for a in item.get("attribute", [])}
            # Use retailer prescription metadata, not inferred drug-name risk categories.
            if attrs.get("is_prescription") != "0":
                continue
            url = urljoin(ORIGIN, attrs.get("producturl", ""))
            parsed = urlparse(url)
            if parsed.scheme != "https" or parsed.netloc != "www.chemistwarehouse.co.nz" or not re.fullmatch(r"/buy/\d+/[a-zA-Z0-9-]+/?", parsed.path):
                continue
            url = parsed._replace(query="", fragment="").geturl()
            attempts += 1
            try:
                product = _cached("page:" + url, lambda: _read_product(url, attrs.get("name", "")))
                if product not in products:
                    products.append(product)
            except (requests.RequestException, ProductLookupError, ValueError):
                failed = True
            if len(products) >= limit or attempts >= 3:
                break
        return products, "found" if products else ("page_unavailable" if failed else "no_verified_product")
    except (requests.RequestException, ProductLookupError, ValueError, KeyError, TypeError, IndexError):
        return [], "search_unavailable"


def identity_has_page_evidence(candidate, product: ProductEvidence) -> bool:
    """Require an identity anchor in page evidence, never a model-only brand mapping."""
    def normalize(value):
        return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))
    def contains(needle, haystack):
        return bool(needle) and f" {normalize(needle)} " in f" {normalize(haystack)} "
    name = candidate.medicine_name
    # Same named brand on an actual page, or original ingredient name(s) in Ingredients.
    if contains(name, product.title):
        return True
    components = re.split(r"\s*[/+]\s*", candidate.composition or name)
    return bool(components) and all(contains(component, product.ingredients) for component in components)
