"""HTTP/session helpers for Webdesk scraper."""

import json
import re
from typing import Any, Dict, List
from urllib.parse import urljoin

import requests


class WebdeskHTTPClientMixin:
    """Networking and session-level behavior."""

    def _build_tasks_table_payload(
        self,
        draw: int = 1,
        start: int = 0,
        length: int = -1,
        only_my_tasks: bool = True,
    ) -> Dict[str, str]:
        """Construye el payload DataTables para /admin/tasks/table."""
        payload: Dict[str, str] = {
            self.csrf_token_name: self.csrf_token,
            "draw": str(draw),
            "order[0][column]": "5",
            "order[0][dir]": "asc",
            "start": str(start),
            "length": str(length),
            "search[value]": "",
            "search[regex]": "false",
            "last_order_identifier": "tasks",
        }

        if only_my_tasks:
            payload["my_tasks"] = "1"

        for idx in range(9):
            payload[f"columns[{idx}][data]"] = str(idx)
            payload[f"columns[{idx}][name]"] = ""
            payload[f"columns[{idx}][searchable]"] = "false" if idx == 0 else "true"
            payload[f"columns[{idx}][orderable]"] = "false" if idx == 0 else "true"
            payload[f"columns[{idx}][search][value]"] = ""
            payload[f"columns[{idx}][search][regex]"] = "false"

        return payload

    def _build_session(self, trust_env: bool) -> requests.Session:
        session = requests.Session()
        session.trust_env = trust_env
        for key, value in self.session.cookies.items():
            session.cookies.set(key, value, domain="webdesk.webcloster.com", path="/")
        headers = self.default_headers.copy()
        if self.csrf_token:
            headers["X-CSRF-Token"] = self.csrf_token
        session.headers.update(headers)
        return session

    def _sync_csrf_from_dashboard(self) -> None:
        dashboard_url = urljoin(self.base_url, "/admin/")
        response = self._request("GET", dashboard_url)
        html = response.text

        match = re.search(r"var\s+csrfData\s*=\s*(\{.*?\})\s*;", html, re.DOTALL)
        if not match:
            return

        try:
            csrf_data = json.loads(match.group(1))
            self.csrf_token_name = csrf_data.get("token_name", self.csrf_token_name)
            formatted = csrf_data.get("formatted", {})
            if self.csrf_token_name in formatted:
                self.csrf_token = formatted[self.csrf_token_name]

                headers = self.default_headers.copy()
                headers["X-CSRF-Token"] = self.csrf_token
                self.session.headers.update(headers)
                self.proxy_fallback_session = self._build_session(trust_env=False)
        except Exception:
            return

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        kwargs.setdefault("timeout", 30)

        if self.proxy_fallback_session is None:
            self.proxy_fallback_session = self._build_session(trust_env=False)

        sessions = [self.session, self.proxy_fallback_session]
        last_error = None
        last_response = None

        for session in sessions:
            try:
                response = session.request(method, url, **kwargs)
                last_response = response
                if response.status_code == 419:
                    continue
                response.raise_for_status()
                return response
            except requests.exceptions.RequestException as exc:
                last_error = exc
                if getattr(exc, "response", None) is not None and exc.response.status_code == 419:
                    last_response = exc.response
                    continue
                if session is sessions[-1]:
                    raise

        if last_response is not None and last_response.status_code == 419:
            raise requests.exceptions.HTTPError(
                f"419 Client Error: proxy reauthentication required for url: {url}",
                response=last_response,
            )
        if last_error is not None:
            raise last_error
        raise requests.exceptions.RequestException(f"Unable to complete request to {url}")

    def setup_session(self, cookies: Dict[str, str], csrf_token: str) -> None:
        """Configura la sesión con cookies y token CSRF."""
        for key, value in cookies.items():
            self.session.cookies.set(key, value, domain="webdesk.webcloster.com", path="/")

        self.csrf_token = csrf_token

        headers = self.default_headers.copy()
        headers["X-CSRF-Token"] = csrf_token
        self.session.headers.update(headers)
        self.proxy_fallback_session = self._build_session(trust_env=False)

        print("✓ Sesión configurada correctamente")

    def get_all_tasks(self, only_my_tasks: bool = True) -> List[Dict[str, Any]]:
        """Obtiene lista de tareas desde /admin/tasks/table."""
        scope_label = "mis tareas" if only_my_tasks else "todas las tareas"
        print(f"\n🔍 Obteniendo {scope_label} desde el servidor...")

        self._sync_csrf_from_dashboard()

        url = urljoin(self.base_url, "/admin/tasks/table")
        payload = self._build_tasks_table_payload(
            draw=1,
            start=0,
            length=-1,
            only_my_tasks=only_my_tasks,
        )

        try:
            response = self._request("POST", url, data=payload)
            data = response.json()
            tasks_data = data.get("aaData", [])

            print(f"✓ Se obtuvieron {len(tasks_data)} tareas")

            tasks_list: List[Dict[str, Any]] = []
            for task_row in tasks_data:
                task_id = None

                if isinstance(task_row, dict):
                    cell = task_row.get("1", "")
                    match = re.search(r"/admin/tasks/view/(\d+)", cell)
                    if match:
                        task_id = match.group(1)
                    elif cell:
                        match = re.search(r">(\d+)<", cell)
                        if match:
                            task_id = match.group(1)
                elif isinstance(task_row, list) and len(task_row) >= 2:
                    task_id = str(task_row[1])

                if task_id:
                    tasks_list.append({"id": task_id, "raw_data": task_row})

            if tasks_list:
                print(f"  → Primeras 5 tareas: {', '.join(t['id'] for t in tasks_list[:5])}")
            else:
                print("  → Sin tareas")

            return tasks_list

        except requests.exceptions.RequestException as e:
            print(f"✗ Error obteniendo lista de tareas: {str(e)}")
            if hasattr(e.response, "text"):
                print(f"  Respuesta: {e.response.text[:200]}")
            return []
        except Exception as e:
            print(f"✗ Error procesando respuesta: {str(e)}")
            return []
