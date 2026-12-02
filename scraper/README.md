# Polite Book Scraper (Books to Scrape)

A polite, deterministic Python scraping pipeline built for FlyRank Backend Track Assignment A9.

## Target classification

- **Target site:** [Books to Scrape](https://books.toscrape.com) (listed on [toscrape.com](https://toscrape.com) as a *Web Scraping Sandbox* — "a fictional bookstore that desperately wants to be scraped" and "a safe place for beginners learning web scraping").
- **Why it is allowed:** The site explicitly states on `toscrape.com` that it is a practice sandbox built for scraping.
- **Robots check:** Requested `https://books.toscrape.com/robots.txt` once — returned `HTTP 404` (**no robots file found**; a missing file is not permission, only the explicit sandbox statement grants permission).
- **Scope:** Only the **first 3 catalogue pages** (`page-1.html` through `page-3.html`) and the **60 book detail pages** linked from them.
- **Data collected:** Public fictional catalogue metadata per book (`title`, `product_url`, `price_text`, `price_gbp`, `availability_text`, `rating_text`, `description`, `source_page`, `fetched_at`). Collecting only these public fictional book fields at a small 3-page scope with caching and rate limiting is appropriate because the data contains no personal information and creates minimal load on a purpose-built sandbox.

> I will not reuse this code on another site without checking its rules and terms first.
