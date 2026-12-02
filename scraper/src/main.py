"""Polite scraping pipeline for Books to Scrape (first 3 catalogue pages)."""

from pathlib import Path
import time
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "cache"
CATALOGUE_START_URL = "https://books.toscrape.com/catalogue/page-1.html"
USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/sid-apsingekar/flyrank-week01-CRUD-app)"
REQUEST_TIMEOUT_SECONDS = 10
REQUEST_DELAY_SECONDS = 0.5
MAX_CATALOGUE_PAGES = 3


def fetch_with_cache(
    url: str,
    cache_path: Path,
    *,
    respect_delay: bool = True,
) -> tuple[str, str]:
    """Fetch a URL politely or read from local cache. Returns (html, source_label)."""
    if cache_path.exists():
        html_bytes = cache_path.read_bytes()
        print(f"CACHE HIT {url} -> {cache_path.name} ({len(html_bytes)} bytes)")
        return html_bytes.decode("utf-8", errors="replace"), "cache"

    if respect_delay:
        time.sleep(REQUEST_DELAY_SECONDS)

    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Unexpected HTTP {response.status_code} for {url}")

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_bytes(response.content)
    print(f"FETCH {url} -> {cache_path.name} ({len(response.content)} bytes)")
    return response.content.decode("utf-8", errors="replace"), "network"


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
        html, _ = fetch_with_cache(current_url, cache_file, respect_delay=(pages_visited > 1))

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


def main() -> None:
    pages, discovered, unique_books = discover_books(CATALOGUE_START_URL)
    print(f"catalogue_pages={pages} discovered={discovered} unique_urls={len(unique_books)}")


if __name__ == "__main__":
    main()
