#!/usr/bin/env python3
"""
Enterprise Web Scraper — CLI entry point.

Usage examples
--------------
# Scrape all enabled sites and export CSV
python main.py

# Scrape a specific site by name fragment
python main.py --site books

# Run with 2 threads and a custom config
python main.py --threads 2 --config my_config.json

# Just list configured sites without scraping
python main.py --list-sites

# Export to a custom filename
python main.py --output my_data.csv
"""

import argparse
import sys

from colorama import Fore, Style, init

from scraper import ScraperEngine

init(autoreset=True)


BANNER = f"""
{Fore.CYAN}{Style.BRIGHT}
 ███████╗ ██████╗██████╗  █████╗ ██████╗ ███████╗██████╗
 ██╔════╝██╔════╝██╔══██╗██╔══██╗██╔══██╗██╔════╝██╔══██╗
 ███████╗██║     ██████╔╝███████║██████╔╝█████╗  ██████╔╝
 ╚════██║██║     ██╔══██╗██╔══██║██╔═══╝ ██╔══╝  ██╔══██╗
 ███████║╚██████╗██║  ██║██║  ██║██║     ███████╗██║  ██║
 ╚══════╝ ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝╚═╝     ╚══════╝╚═╝  ╚═╝
{Style.RESET_ALL}
{Fore.WHITE}  Enterprise Web Scraping Automation Tool  v1.0.0{Style.RESET_ALL}
{Fore.YELLOW}  Configurable | Multi-threaded | Deduplication | CSV Export{Style.RESET_ALL}
"""


def parse_args():
    parser = argparse.ArgumentParser(
        prog="scraper",
        description="Enterprise web scraping automation tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--config",
        default="config.json",
        metavar="FILE",
        help="Path to JSON config file (default: config.json)",
    )
    parser.add_argument(
        "--site",
        nargs="+",
        metavar="NAME",
        help="Scrape only sites whose name contains NAME (case-insensitive). "
             "Multiple values are OR-ed. Example: --site books quotes",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=None,
        metavar="N",
        help="Override max worker threads from config",
    )
    parser.add_argument(
        "--output",
        metavar="FILE",
        default=None,
        help="Custom output CSV filename (saved in output/ dir)",
    )
    parser.add_argument(
        "--list-sites",
        action="store_true",
        help="Print configured sites and exit without scraping",
    )
    parser.add_argument(
        "--no-export",
        action="store_true",
        help="Run scrape but skip CSV export (dry run / preview)",
    )
    return parser.parse_args()


def list_sites(engine: ScraperEngine):
    sites = engine.sites
    print(f"\n{Fore.CYAN}{'─'*55}")
    print(f"  Configured Sites ({len(sites)} total)")
    print(f"{'─'*55}{Style.RESET_ALL}")
    for i, s in enumerate(sites, 1):
        status = f"{Fore.GREEN}ENABLED{Style.RESET_ALL}" if s.get("enabled", True) else f"{Fore.RED}DISABLED{Style.RESET_ALL}"
        pages = len(s.get("pages", []))
        print(
            f"  {i}. {Fore.WHITE}{Style.BRIGHT}{s['name']:<35}{Style.RESET_ALL} "
            f"{status}  {pages} page(s)"
        )
        print(f"     URL: {Fore.YELLOW}{s['base_url']}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{'─'*55}{Style.RESET_ALL}\n")


def preview_results(items, n=5):
    if not items:
        return
    print(f"\n{Fore.CYAN}{'─'*60}")
    print(f"  Preview — first {min(n, len(items))} of {len(items)} items")
    print(f"{'─'*60}{Style.RESET_ALL}")
    for item in items[:n]:
        print(f"  {Fore.WHITE}{Style.BRIGHT}{item.name[:50]}{Style.RESET_ALL}")
        print(f"    Site  : {item.site}")
        print(f"    Price : {Fore.GREEN}{item.price}{Style.RESET_ALL}")
        if item.description and item.description != "N/A":
            print(f"    Desc  : {item.description[:80]}")
        print()


def main():
    print(BANNER)
    args = parse_args()

    try:
        engine = ScraperEngine(config_path=args.config)
    except FileNotFoundError:
        print(f"{Fore.RED}Config file '{args.config}' not found.{Style.RESET_ALL}")
        sys.exit(1)
    except Exception as e:
        print(f"{Fore.RED}Failed to load config: {e}{Style.RESET_ALL}")
        sys.exit(1)

    if args.list_sites:
        list_sites(engine)
        sys.exit(0)

    # Run the scrape
    items = engine.run(
        site_filter=args.site,
        max_threads=args.threads,
    )

    if not items:
        print(f"{Fore.YELLOW}No items were scraped. Check your config or network.{Style.RESET_ALL}")
        sys.exit(0)

    # Show summary + preview
    engine.print_summary(items)
    preview_results(items)

    # Export
    if not args.no_export:
        csv_path = engine.export_csv(items=items, filename=args.output)
        if csv_path:
            print(f"{Fore.CYAN}Done! Results saved to: {Fore.WHITE}{Style.BRIGHT}{csv_path}{Style.RESET_ALL}")
    else:
        print(f"{Fore.YELLOW}Export skipped (--no-export flag set).{Style.RESET_ALL}")


if __name__ == "__main__":
    main()
