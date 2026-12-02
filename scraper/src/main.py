"""Polite scraping pipeline for Books to Scrape (first 3 catalogue pages)."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "cache"
DETAIL_CACHE_DIR = CACHE_DIR / "books"
CATALOGUE_START_URL = "https://books.toscrape.com/catalogue/page-1.html"
USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/sid-apsingekar/flyrank-week01-CRUD-app)"
REQUEST_TIMEOUT_SECONDS = 10
REQUEST_DELAY_SECONDS = 0.5
MAX_CATALOGUE_PAGES = 3
RATING_CLASSES = {"One", "Two", "Three", "Four", "Five"}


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


def discover_books(start_url: str, max_pages: int = MAX_CATALOGUE_PAGES) -> tuple[int, int, list[tuple[str, str]]]:
    """Crawl up to max_pages catalogue pages and return (pages_count, discovered_count, unique_book_entries)."""
    current_url: str | None = start_url
    pages_visited = 0
    discovered_count = 0
    seen_urls: set[str] = set()
    unique_books: list[tuple[str, str]] = []

    while current_url and pages_visited < max_pages:
        pages_visited += 1
        cache_file = CACHE_DIR / f"catalogue-page-{pages_visited}.html"
        html, _, _ = fetch_with_cache(current_url, cache_file, respect_delay=(pages_visited > 1))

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
    """Extract the eight raw book fields scoped strictly to the product_page container."""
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


def main() -> None:
    with requests.Session() as session:
        session.headers.update({"User-Agent": USER_AGENT})
        pages, discovered, unique_books = discover_books(CATALOGUE_START_URL)
        print(f"catalogue_pages={pages} discovered={discovered} unique_urls={len(unique_books)}")

        raw_records: list[dict] = []
        for book_url, source_page in unique_books:
            html, _, fetched_at = fetch_with_cache(
                book_url,
                _detail_cache_path(book_url),
                session=session,
                quiet=True,
            )
            record = extract_book_record(html, book_url, source_page, fetched_at)
            raw_records.append(record)

    if raw_records:
        print(json.dumps(raw_records[0], indent=2, ensure_ascii=False))
    print(f"detail_pages={len(raw_records)}")


if __name__ == "__main__":
    main()
