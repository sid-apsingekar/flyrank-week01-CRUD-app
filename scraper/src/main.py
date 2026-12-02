"""Polite scraping pipeline for Books to Scrape (first 3 catalogue pages)."""

from pathlib import Path
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "cache"
CATALOGUE_PAGE_1_URL = "https://books.toscrape.com/catalogue/page-1.html"
USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/sid-apsingekar/flyrank-week01-CRUD-app)"
REQUEST_TIMEOUT_SECONDS = 10


def fetch_with_cache(url: str, cache_path: Path) -> tuple[str, str]:
    """Fetch a URL politely or read from local cache. Returns (html, source_label)."""
    if cache_path.exists():
        html_bytes = cache_path.read_bytes()
        print(f"CACHE HIT {url} -> {cache_path.name} ({len(html_bytes)} bytes)")
        return html_bytes.decode("utf-8", errors="replace"), "cache"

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


def main() -> None:
    cache_file = CACHE_DIR / "catalogue-page-1.html"
    html, _ = fetch_with_cache(CATALOGUE_PAGE_1_URL, cache_file)
    print(f"Loaded HTML length: {len(html)} chars")


if __name__ == "__main__":
    main()
