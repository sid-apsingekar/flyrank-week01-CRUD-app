"""Polite scraping pipeline for Books to Scrape (first 3 catalogue pages)."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time
from typing import Literal
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, ValidationError, field_validator
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "cache"
DETAIL_CACHE_DIR = CACHE_DIR / "books"
OUTPUT_DIR = BASE_DIR / "output"
BOOKS_OUTPUT_PATH = OUTPUT_DIR / "books.json"
ERRORS_OUTPUT_PATH = OUTPUT_DIR / "errors.json"

CATALOGUE_START_URL = "https://books.toscrape.com/catalogue/page-1.html"
USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/sid-apsingekar/flyrank-week01-CRUD-app)"
REQUEST_TIMEOUT_SECONDS = 10
REQUEST_DELAY_SECONDS = 0.5
MAX_CATALOGUE_PAGES = 3
RATING_CLASSES = {"One", "Two", "Three", "Four", "Five"}
PRICE_RE = re.compile(r"£\s*([0-9]+(?:\.[0-9]{1,2})?)")


class BookRecord(BaseModel):
    """Validated schema for each normalized book record."""

    title: str = Field(min_length=1)
    product_url: str
    price_text: str = Field(min_length=1)
    price_gbp: float = Field(ge=0)
    availability_text: str = Field(min_length=1)
    rating_text: Literal["One", "Two", "Three", "Four", "Five"]
    description: str | None = None
    source_page: str
    fetched_at: str = Field(min_length=1)

    @field_validator("product_url", "source_page")
    @classmethod
    def must_be_https_url(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("URL must start with https://")
        return value


def parse_price_gbp(price_text: str) -> float | None:
    """Normalize a raw GBP price string like '£51.77' into a float."""
    match = PRICE_RE.search(price_text)
    if not match:
        return None
    return float(match.group(1))


def fetch_with_cache(
    url: str,
    cache_path: Path,
    *,
    session: requests.Session | None = None,
    respect_delay: bool = True,
    quiet: bool = False,
) -> tuple[str, str, str]:
    """Fetch a URL politely or read from cache. Returns (html, source_label, fetched_at)."""
    if cache_path.exists():
        html_bytes = cache_path.read_bytes()
        mtime = datetime.fromtimestamp(cache_path.stat().st_mtime, tz=timezone.utc)
        fetched_at = mtime.strftime("%Y-%m-%dT%H:%M:%SZ")
        if not quiet:
            print(f"CACHE HIT {url} -> {cache_path.name} ({len(html_bytes)} bytes)")
        return html_bytes.decode("utf-8", errors="replace"), "cache", fetched_at

    if respect_delay:
        time.sleep(REQUEST_DELAY_SECONDS)

    http = session or requests
    response = http.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Unexpected HTTP {response.status_code} for {url}")

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_bytes(response.content)
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not quiet:
        print(f"FETCH {url} -> {cache_path.name} ({len(response.content)} bytes)")
    return response.content.decode("utf-8", errors="replace"), "network", fetched_at


def _detail_cache_path(book_url: str) -> Path:
    """Build a bounded-length, collision-free cache filename for a book detail URL."""
    parts = [p for p in urlparse(book_url).path.split("/") if p and p != "index.html"]
    slug = parts[-1][:40] if parts else "book"
    digest = hashlib.sha256(book_url.encode()).hexdigest()[:12]
    return DETAIL_CACHE_DIR / f"{slug}-{digest}.html"


def discover_books(
    start_url: str,
    max_pages: int = MAX_CATALOGUE_PAGES,
    *,
    session: requests.Session | None = None,
) -> tuple[int, int, list[tuple[str, str]]]:
    """Crawl up to max_pages catalogue pages and return (pages_count, discovered_count, unique_book_entries)."""
    current_url: str | None = start_url
    pages_visited = 0
    discovered_count = 0
    seen_urls: set[str] = set()
    unique_books: list[tuple[str, str]] = []

    while current_url and pages_visited < max_pages:
        pages_visited += 1
        cache_file = CACHE_DIR / f"catalogue-page-{pages_visited}.html"
        html, _, _ = fetch_with_cache(
            current_url,
            cache_file,
            session=session,
            respect_delay=(pages_visited > 1),
        )

        soup = BeautifulSoup(html, "html.parser")
        for link in soup.select("article.product_pod h3 a"):
            href = link.get("href")
            if not href:
                continue
            absolute_url = urljoin(current_url, href)
            discovered_count += 1
            if absolute_url not in seen_urls:
                seen_urls.add(absolute_url)
                unique_books.append((absolute_url, current_url))

        next_link = soup.select_one("li.next a")
        current_url = urljoin(current_url, next_link["href"]) if next_link and next_link.get("href") else None

    return pages_visited, discovered_count, unique_books


def extract_book_record(html: str, product_url: str, source_page: str, fetched_at: str) -> dict:
    """Extract raw book fields scoped strictly to the product_page container."""
    soup = BeautifulSoup(html, "html.parser")
    product_area = soup.select_one("article.product_page")
    if product_area is None:
        raise ValueError(f"Missing article.product_page container on {product_url}")

    product_main = product_area.select_one("div.product_main")
    if product_main is None:
        raise ValueError(f"Missing div.product_main container on {product_url}")

    title_el = product_main.select_one("h1")
    price_el = product_main.select_one("p.price_color")
    availability_el = product_main.select_one("p.instock.availability")
    rating_el = product_main.select_one("p.star-rating")

    rating_text = None
    if rating_el:
        for cls in rating_el.get("class", []):
            if cls in RATING_CLASSES:
                rating_text = cls
                break

    description_el = product_area.select_one("#product_description ~ p")
    description = description_el.get_text(" ", strip=True) if description_el else None

    return {
        "title": title_el.get_text(" ", strip=True) if title_el else "",
        "product_url": product_url,
        "price_text": price_el.get_text(" ", strip=True) if price_el else "",
        "availability_text": availability_el.get_text(" ", strip=True) if availability_el else "",
        "rating_text": rating_text or "",
        "description": description if description else None,
        "source_page": source_page,
        "fetched_at": fetched_at,
    }


def normalize_and_validate(raw_record: dict) -> BookRecord:
    """Normalize raw fields and validate against the BookRecord Pydantic schema."""
    price_gbp = parse_price_gbp(raw_record.get("price_text", ""))
    candidate = {
        **raw_record,
        "price_gbp": price_gbp,
    }
    return BookRecord.model_validate(candidate)


def save_validated_books(records: list[BookRecord], output_path: Path = BOOKS_OUTPUT_PATH) -> int:
    """Write validated records idempotently keyed by canonical product_url."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    by_url: dict[str, dict] = {}
    for record in records:
        by_url[record.product_url] = record.model_dump()
    ordered = list(by_url.values())
    output_path.write_text(json.dumps(ordered, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(ordered)


def save_errors(errors: list[dict], errors_path: Path = ERRORS_OUTPUT_PATH) -> None:
    """Write invalid records and validation failure reasons to errors.json."""
    errors_path.parent.mkdir(parents=True, exist_ok=True)
    errors_path.write_text(json.dumps(errors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    with requests.Session() as session:
        session.headers.update({"User-Agent": USER_AGENT})
        pages, discovered, unique_books = discover_books(CATALOGUE_START_URL, session=session)
        print(f"catalogue_pages={pages} discovered={discovered} unique_urls={len(unique_books)}")

        valid_records: list[BookRecord] = []
        invalid_records: list[dict] = []

        for book_url, source_page in unique_books:
            html, _, fetched_at = fetch_with_cache(
                book_url,
                _detail_cache_path(book_url),
                session=session,
                quiet=True,
            )
            raw = extract_book_record(html, book_url, source_page, fetched_at)
            try:
                valid_records.append(normalize_and_validate(raw))
            except ValidationError as exc:
                invalid_records.append({
                    "product_url": book_url,
                    "reason": str(exc),
                    "raw": raw,
                })

    stored_count = save_validated_books(valid_records)
    save_errors(invalid_records)
    print(f"valid_records={stored_count} invalid_records={len(invalid_records)}")


if __name__ == "__main__":
    main()
