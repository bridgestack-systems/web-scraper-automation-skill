# Enterprise Web Scraping Automation Tool

A production-ready, multi-threaded web scraping tool built with Python and BeautifulSoup4. Designed for competitor pricing monitoring, product data collection, and content aggregation — fully configurable via JSON with zero code changes required.

---

## Features

| Feature | Details |
|---|---|
| **Multi-threaded** | Configurable thread pool (default: 4 workers) |
| **Retry logic** | Exponential back-off on failures + rate-limit handling |
| **Deduplication** | SHA-256 fingerprinting eliminates duplicate records |
| **Random delays** | Configurable min/max polite delays between requests |
| **Rotating user-agents** | Mimics real browser traffic |
| **CSS selector config** | Target any site by editing `config.json` — no code changes |
| **Timestamped CSV export** | `output/scrape_YYYYMMDD_HHMMSS.csv` |
| **Progress bar** | Real-time `tqdm` progress with per-site item counts |
| **Coloured output** | At-a-glance status via `colorama` |
| **CLI flags** | Filter sites, override threads, dry-run mode |

---

## Screenshot

```
 ███████╗ ██████╗██████╗  █████╗ ██████╗ ███████╗██████╗
 ██╔════╝██╔════╝██╔══██╗██╔══██╗██╔══██╗██╔════╝██╔══██╗
 ███████╗██║     ██████╔╝███████║██████╔╝█████╗  ██████╔╝
 ...

  Enterprise Web Scraping Automation Tool  v1.0.0
  Configurable | Multi-threaded | Deduplication | CSV Export

============================================================
  Enterprise Web Scraper
  Sites: 3  |  Pages: 8  |  Threads: 4
============================================================

Scraping |████████████████████| 8/8 pages [00:14<00:00]

Scraped 210 unique items across 3 site(s).

────────────────────────────────────────
  SUMMARY  (210 total unique items)
────────────────────────────────────────
  Books to Scrape                         60 items  ████████████████████████████████
  Quotes to Scrape                        90 items  █████████████████████████████████████
  Toscrape.com Products                   60 items  ████████████████████████████████

Exported 210 rows → output/scrape_20260311_142305.csv
```

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Run (scrape all enabled sites)

```bash
python main.py
```

### 3. Output

Results are saved to `output/scrape_YYYYMMDD_HHMMSS.csv` with columns:

```
site, name, price, description, category, url, scraped_at
```

---

## CLI Reference

```
python main.py [OPTIONS]

Options:
  --config FILE       Path to JSON config (default: config.json)
  --site NAME [...]   Scrape only matching sites (case-insensitive fragment)
  --threads N         Override max worker threads
  --output FILE       Custom CSV filename (saved in output/ dir)
  --list-sites        Print configured sites and exit
  --no-export         Dry run: scrape but skip CSV export
  -h, --help          Show this help message
```

### Examples

```bash
# Scrape only the Books site
python main.py --site books

# Scrape Quotes and Books with 2 threads
python main.py --site quotes books --threads 2

# Preview results without writing CSV
python main.py --no-export

# Use a custom config file
python main.py --config configs/my_store.json

# List all configured sites
python main.py --list-sites
```

---

## Configuration (`config.json`)

### Settings

| Key | Default | Description |
|---|---|---|
| `max_threads` | `4` | Max concurrent scraping threads |
| `request_timeout` | `30` | HTTP timeout in seconds |
| `retry_attempts` | `3` | Retries before giving up on a URL |
| `retry_delay` | `2` | Base delay between retries (doubles on each attempt) |
| `min_delay` | `1.0` | Minimum polite delay between page requests |
| `max_delay` | `3.0` | Maximum polite delay between page requests |
| `output_dir` | `"output"` | Directory for CSV exports |

### Adding a new site

```json
{
  "name": "My Competitor Store",
  "base_url": "https://example-store.com",
  "pages": ["/products/", "/products/page/2/"],
  "selectors": {
    "items": ".product-card",
    "name": ".product-title",
    "price": ".product-price",
    "description": ".product-description",
    "category": ".breadcrumb .current"
  },
  "enabled": true
}
```

**How to find CSS selectors:** Open the target page in Chrome → right-click an element → *Inspect* → in DevTools, right-click the highlighted element → *Copy → Copy selector*.

---

## Project Structure

```
web-scraper-automation-skill/
├── scraper.py          # Core scraping engine (threading, retry, dedup, export)
├── main.py             # CLI entry point
├── config.json         # Sites, selectors, and settings
├── requirements.txt    # Python dependencies
├── output/             # Timestamped CSV exports (git-ignored)
│   └── .gitkeep
├── .gitignore
└── README.md
```

---

## Pre-configured Demo Sites

| Site | URL | Data |
|---|---|---|
| **Books to Scrape** | books.toscrape.com | Book titles, prices |
| **Quotes to Scrape** | quotes.toscrape.com | Quotes, authors, tags |
| **Webscraper.io Laptops** | webscraper.io/test-sites | Laptop names, prices |

> All three are legal test/demo scraping targets designed for this purpose.

---

## Production Tips

- **Respect `robots.txt`** — review `/robots.txt` before targeting a real site.
- **Add session cookies** — set in `scraper.py`'s `self.session.cookies` for authenticated scraping.
- **Proxy rotation** — pass a proxy dict to `self.session.get(..., proxies=proxies)` for large-scale runs.
- **Scheduling** — run via cron: `0 6 * * * cd /path/to/scraper && python main.py`
- **Alerts** — pipe `export_csv()` result to a Slack webhook or email when new price changes are detected.

---

## Dependencies

- [requests](https://docs.python-requests.org/) — HTTP client
- [beautifulsoup4](https://www.crummy.com/software/BeautifulSoup/) — HTML parsing
- [lxml](https://lxml.de/) — Fast XML/HTML parser (BS4 backend)
- [tqdm](https://tqdm.github.io/) — Progress bars
- [colorama](https://pypi.org/project/colorama/) — Cross-platform coloured terminal output
