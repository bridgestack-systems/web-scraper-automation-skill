"""
Enterprise Web Scraping Engine
Handles multi-threaded scraping, retry logic, deduplication, and CSV export.
"""

import csv
import hashlib
import json
import logging
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import Dict, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from colorama import Fore, Style, init
from tqdm import tqdm

init(autoreset=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


@dataclass
class ScrapedItem:
    site: str
    name: str
    price: str
    description: str
    category: str
    url: str
    scraped_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def fingerprint(self) -> str:
        """SHA-256 fingerprint for deduplication."""
        raw = f"{self.site}|{self.name}|{self.price}".lower().strip()
        return hashlib.sha256(raw.encode()).hexdigest()


class ScraperEngine:
    def __init__(self, config_path: str = "config.json"):
        with open(config_path, "r") as f:
            self.config = json.load(f)

        self.settings = self.config["settings"]
        self.sites = self.config["sites"]
        self.output_dir = self.settings.get("output_dir", "output")
        os.makedirs(self.output_dir, exist_ok=True)

        self._seen: set = set()
        self._seen_lock = Lock()
        self._results: List[ScrapedItem] = []
        self._results_lock = Lock()

        self.session = requests.Session()
        self.session.headers.update({"Accept-Language": "en-US,en;q=0.9"})

    # ------------------------------------------------------------------
    # HTTP helpers
    # ------------------------------------------------------------------

    def _random_ua(self) -> str:
        agents = self.settings.get("user_agents", [
            "Mozilla/5.0 (compatible; EnterpriseBot/1.0)"
        ])
        return random.choice(agents)

    def _get(self, url: str) -> Optional[requests.Response]:
        """GET with retry + exponential back-off."""
        attempts = self.settings.get("retry_attempts", 3)
        delay = self.settings.get("retry_delay", 2)
        timeout = self.settings.get("request_timeout", 30)

        for attempt in range(1, attempts + 1):
            try:
                self.session.headers["User-Agent"] = self._random_ua()
                resp = self.session.get(url, timeout=timeout)
                resp.raise_for_status()
                return resp
            except requests.exceptions.HTTPError as e:
                status = e.response.status_code if e.response else 0
                if status == 429:
                    wait = delay * (2 ** attempt)
                    logger.warning(
                        f"{Fore.YELLOW}Rate-limited on {url}. "
                        f"Waiting {wait}s (attempt {attempt}/{attempts})"
                    )
                    time.sleep(wait)
                elif status in (403, 404):
                    logger.warning(f"{Fore.YELLOW}HTTP {status} for {url} — skipping")
                    return None
                else:
                    logger.warning(
                        f"{Fore.YELLOW}HTTP error {status} on {url} "
                        f"(attempt {attempt}/{attempts}): {e}"
                    )
                    time.sleep(delay * attempt)
            except requests.exceptions.ConnectionError:
                logger.warning(
                    f"{Fore.YELLOW}Connection error on {url} "
                    f"(attempt {attempt}/{attempts})"
                )
                time.sleep(delay * attempt)
            except requests.exceptions.Timeout:
                logger.warning(
                    f"{Fore.YELLOW}Timeout on {url} (attempt {attempt}/{attempts})"
                )
                time.sleep(delay * attempt)
            except Exception as e:
                logger.error(f"{Fore.RED}Unexpected error fetching {url}: {e}")
                return None

        logger.error(f"{Fore.RED}All {attempts} attempts failed for {url}")
        return None

    def _polite_delay(self):
        lo = self.settings.get("min_delay", 1.0)
        hi = self.settings.get("max_delay", 3.0)
        time.sleep(random.uniform(lo, hi))

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------

    def _text(self, tag, selector: Optional[str]) -> str:
        """Safe text extraction from a BeautifulSoup tag."""
        if not selector or not tag:
            return ""
        try:
            el = tag.select_one(selector)
            return el.get_text(strip=True) if el else ""
        except Exception:
            return ""

    def _parse_page(self, html: str, url: str, site_cfg: dict) -> List[ScrapedItem]:
        sel = site_cfg.get("selectors", {})
        soup = BeautifulSoup(html, "lxml")
        items_sel = sel.get("items", "")
        if not items_sel:
            return []

        elements = soup.select(items_sel)
        parsed: List[ScrapedItem] = []

        for el in elements:
            name = self._text(el, sel.get("name"))
            if not name:
                continue

            price = self._text(el, sel.get("price"))
            description = self._text(el, sel.get("description"))
            category = self._text(el, sel.get("category"))

            # Trim description to avoid bloat (max 200 chars)
            if description and len(description) > 200:
                description = description[:197] + "..."

            item = ScrapedItem(
                site=site_cfg["name"],
                name=name,
                price=price or "N/A",
                description=description or "N/A",
                category=category or "N/A",
                url=url,
            )
            parsed.append(item)

        return parsed

    # ------------------------------------------------------------------
    # Per-page scrape
    # ------------------------------------------------------------------

    def _scrape_page(self, url: str, site_cfg: dict, pbar: tqdm) -> int:
        resp = self._get(url)
        new_count = 0

        if resp and resp.status_code == 200:
            items = self._parse_page(resp.text, url, site_cfg)
            for item in items:
                fp = item.fingerprint()
                with self._seen_lock:
                    if fp in self._seen:
                        continue
                    self._seen.add(fp)

                with self._results_lock:
                    self._results.append(item)
                    new_count += 1

            pbar.set_postfix_str(
                f"{Fore.GREEN}{site_cfg['name']}: +{new_count} items"
            )

        pbar.update(1)
        self._polite_delay()
        return new_count

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(
        self,
        site_filter: Optional[List[str]] = None,
        max_threads: Optional[int] = None,
    ) -> List[ScrapedItem]:
        """Scrape all enabled sites (or the filtered subset) in parallel threads."""
        enabled = [
            s for s in self.sites
            if s.get("enabled", True)
            and (
                site_filter is None
                or any(f.lower() in s["name"].lower() for f in site_filter)
            )
        ]

        if not enabled:
            logger.warning("No matching enabled sites found.")
            return []

        # Build a flat list of (url, site_cfg) tasks
        tasks: List[tuple] = []
        for site in enabled:
            base = site["base_url"].rstrip("/")
            for page in site.get("pages", ["/"]):
                url = urljoin(base + "/", page.lstrip("/"))
                tasks.append((url, site))

        threads = max_threads or self.settings.get("max_threads", 4)
        self._results.clear()
        self._seen.clear()

        print(
            f"\n{Fore.CYAN}{'='*60}\n"
            f"  Enterprise Web Scraper\n"
            f"  Sites: {len(enabled)}  |  Pages: {len(tasks)}  |  Threads: {threads}\n"
            f"{'='*60}{Style.RESET_ALL}\n"
        )

        with tqdm(
            total=len(tasks),
            desc="Scraping",
            unit="page",
            colour="cyan",
            bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} pages [{elapsed}<{remaining}]",
        ) as pbar:
            with ThreadPoolExecutor(max_workers=threads) as executor:
                futures = {
                    executor.submit(self._scrape_page, url, cfg, pbar): url
                    for url, cfg in tasks
                }
                for future in as_completed(futures):
                    try:
                        future.result()
                    except Exception as e:
                        logger.error(
                            f"{Fore.RED}Thread error for {futures[future]}: {e}"
                        )

        print(
            f"\n{Fore.GREEN}Scraped {len(self._results)} unique items "
            f"across {len(enabled)} site(s).{Style.RESET_ALL}"
        )
        return list(self._results)

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def export_csv(
        self,
        items: Optional[List[ScrapedItem]] = None,
        filename: Optional[str] = None,
    ) -> str:
        """Write results to a timestamped CSV and return the file path."""
        data = items if items is not None else self._results
        if not data:
            logger.warning("Nothing to export.")
            return ""

        if not filename:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"scrape_{ts}.csv"

        path = os.path.join(self.output_dir, filename)

        fieldnames = ["site", "name", "price", "description", "category", "url", "scraped_at"]
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for item in data:
                writer.writerow({
                    "site": item.site,
                    "name": item.name,
                    "price": item.price,
                    "description": item.description,
                    "category": item.category,
                    "url": item.url,
                    "scraped_at": item.scraped_at,
                })

        print(
            f"{Fore.GREEN}Exported {len(data)} rows → "
            f"{Fore.WHITE}{Style.BRIGHT}{path}{Style.RESET_ALL}"
        )
        return path

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    def print_summary(self, items: Optional[List[ScrapedItem]] = None):
        data = items if items is not None else self._results
        if not data:
            print(f"{Fore.YELLOW}No data to summarise.")
            return

        by_site: Dict[str, int] = {}
        for item in data:
            by_site[item.site] = by_site.get(item.site, 0) + 1

        print(f"\n{Fore.CYAN}{'─'*40}")
        print(f"  SUMMARY  ({len(data)} total unique items)")
        print(f"{'─'*40}{Style.RESET_ALL}")
        for site, count in sorted(by_site.items(), key=lambda x: -x[1]):
            bar = Fore.GREEN + "█" * min(count // 2, 30) + Style.RESET_ALL
            print(f"  {site:<35} {count:>4} items  {bar}")
        print(f"{Fore.CYAN}{'─'*40}{Style.RESET_ALL}\n")
