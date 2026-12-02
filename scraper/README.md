# Polite Book Scraper (Books to Scrape)

A polite, deterministic Python scraping pipeline built for FlyRank Backend Track Assignment A9. It downloads the first 3 catalogue pages of Books to Scrape, extracts and normalizes all 60 book detail pages, validates every record with Pydantic, survives broken pages without crashing, and writes an honest run report.

## Target classification

- **Target site:** [Books to Scrape](https://books.toscrape.com) (listed on [toscrape.com](https://toscrape.com) as a *Web Scraping Sandbox* — "a fictional bookstore that desperately wants to be scraped" and "a safe place for beginners learning web scraping").
- **Why it is allowed:** The site explicitly states on `toscrape.com` that it is a practice sandbox built for scraping.
- **Robots check:** Requested `https://books.toscrape.com/robots.txt` once — returned `HTTP 404` (**no robots file found**; a missing file is not permission, only the explicit sandbox statement grants permission).
- **Scope:** Only the **first 3 catalogue pages** (`page-1.html` through `page-3.html`) and the **60 book detail pages** linked from them.
- **Data collected:** Public fictional catalogue metadata per book (`title`, `product_url`, `price_text`, `price_gbp`, `availability_text`, `rating_text`, `description`, `source_page`, `fetched_at`). Collecting only these public fictional book fields at a small 3-page scope with caching and rate limiting is appropriate because the data contains no personal information and creates minimal load on a purpose-built sandbox.

> I will not reuse this code on another site without checking its rules and terms first.

## Stack & install (Python lane)

- **Language:** Python 3.10+
- **Libraries:** `requests`, `beautifulsoup4`, `pydantic`

```bash
cd scraper
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

## Run the scraper

Run the full pipeline with one command:

```bash
python src/main.py
```

To verify failure survival locally without touching the target site with broken requests:

```bash
python src/main.py --fake-url http://127.0.0.1:59999/fake-book/index.html
```

Outputs written to `output/`:
- `output/books.json` — 60 schema-validated, deduplicated records (idempotent across reruns)
- `output/errors.json` — failed URLs or validation errors with reasons
- `output/run-report.json` — timing, fetch/cache counts, valid/invalid/failed totals

## Record schema (`BookRecord`)

Validated via Pydantic in `src/main.py` before any record enters `output/books.json`:

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `title` | `string` | Yes | Non-empty book title from `div.product_main h1` |
| `product_url` | `string` | Yes | Canonical `https://` URL (deduplication key) |
| `price_text` | `string` | Yes | Raw price string (e.g. `"£51.77"`) |
| `price_gbp` | `number (float)` | Yes | Normalized numeric GBP value (`>= 0`, e.g. `51.77`) |
| `availability_text` | `string` | Yes | Stock status text (e.g. `"In stock (22 available)"`) |
| `rating_text` | `"One" \| "Two" \| "Three" \| "Four" \| "Five"` | Yes | Star rating class from `p.star-rating` |
| `description` | `string \| null` | Optional | Product description if present, else `null` |
| `source_page` | `string` | Yes | Catalogue page `https://` URL where the book was discovered |
| `fetched_at` | `string` | Yes | UTC ISO-8601 timestamp provenance |

## Politeness rules

- **Identifying User-Agent:** Every HTTP request sends `FlyRankInternship-A9/1.0 (+https://github.com/sid-apsingekar/flyrank-week01-CRUD-app)`.
- **Delay:** Waits at least `500 ms` (`0.5s`) before each real network request (`cache/` hits require no delay).
- **Timeout:** `10s` request timeout so hanging connections never stall indefinitely.
- **Caching:** Raw HTML responses are saved under `cache/` (git-ignored) so reruns read locally instead of re-requesting pages from the server.
- **Polite retries:** Retries **at most once** (after `1s`) only on timeouts, connection resets, or `5xx` responses; never retries `403`, `404`, or other `4xx` responses.

## Real run report (`output/run-report.json`)

```json
{
  "start_time": "2026-12-02T18:22:31Z",
  "duration_seconds": 0.413,
  "catalogue_pages": 3,
  "discovered_urls": 60,
  "unique_urls": 60,
  "pages_fetched": 0,
  "cache_hits": 63,
  "valid_records": 60,
  "invalid_records": 0,
  "failed_pages": 0
}
```

Why no browser was needed: the data is already in the HTML the server sends, so a browser would only add cost.

## Honest limitation

This scraper relies on Books to Scrape's current CSS selectors (`article.product_page`, `div.product_main`, `p.price_color`) and `£` currency prefix, and is intentionally capped at the first 3 catalogue pages; if the site's markup or currency format changes, records will fail validation into `errors.json` rather than adapting automatically.

## Ethics note

Always use an official API when one exists instead of scraping HTML. Never bypass logins, paywalls, CAPTCHAs, or rate-limit blocks, and collect only the minimal fields needed for the task at a respectful pace.
