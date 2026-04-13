"""Main scraper class composed from smaller mixins."""

from pathlib import Path

import requests

from .client import WebdeskHTTPClientMixin
from .pdf_export import WebdeskPDFExportMixin
from .reporting import WebdeskOutputMixin
from .tasks import WebdeskTaskDetailsMixin


class WebdeskHTTPScraper(
    WebdeskHTTPClientMixin,
    WebdeskTaskDetailsMixin,
    WebdeskPDFExportMixin,
    WebdeskOutputMixin,
):
    """Scraper de Webdesk usando peticiones HTTP directas a los endpoints de la API."""

    def __init__(self, base_url: str = "https://webdesk.webcloster.com"):
        self.base_url = base_url
        self.output_dir = Path("scraped_data")
        self.attachments_dir = Path("attachments")
        self.output_dir.mkdir(exist_ok=True)
        self.attachments_dir.mkdir(exist_ok=True)

        self.tasks = []
        self.session = requests.Session()
        self.session.trust_env = True
        self.csrf_token = ""
        self.csrf_token_name = "csrf_token_name"
        self.proxy_fallback_session = None

        self.default_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "es-ES,es;q=0.9",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Origin": self.base_url,
            "Referer": f"{self.base_url}/admin/",
        }
