"""Backward-compatible entrypoint for the modular Webdesk scraper."""

import sys

from webdesk_http_scraper import WebdeskHTTPScraper


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


__all__ = ["WebdeskHTTPScraper"]


def _print_usage() -> None:
    print("Webdesk HTTP Scraper")
    print("=" * 70)
    print("Este modulo mantiene compatibilidad de import:")
    print("  from http_scraper import WebdeskHTTPScraper")
    print()
    print("Para ejecutar el flujo completo usa:")
    print("  python run_http_scraper.py")


if __name__ == "__main__":
    _print_usage()
