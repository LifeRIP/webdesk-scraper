"""Task parsing and scraping flow for Webdesk scraper."""

import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup


class WebdeskTaskDetailsMixin:
    """Task-detail extraction methods."""

    def _apply_table_row_fallback(self, task_info: Dict[str, Any], task_row: Any) -> Dict[str, Any]:
        """Completa campos faltantes usando la fila resumida de DataTables."""
        if not isinstance(task_row, dict):
            return task_info

        def _cell_soup(key: str) -> Optional[BeautifulSoup]:
            cell = task_row.get(key, "")
            if not cell:
                return None
            return BeautifulSoup(str(cell), "html.parser")

        name_cell = _cell_soup("2")
        if name_cell:
            if not task_info.get("titulo"):
                title_link = name_cell.select_one("a.main-tasks-table-href-name")
                if title_link:
                    task_info["titulo"] = title_link.get_text(" ", strip=True)
            if not task_info.get("proyecto"):
                related_link = name_cell.select_one("a.task-table-related")
                if related_link:
                    task_info["proyecto"] = related_link.get_text(" ", strip=True)

        if not task_info.get("estado"):
            status_cell = _cell_soup("3")
            if status_cell:
                status_link = status_cell.select_one("a")
                if status_link:
                    task_info["estado"] = status_link.get_text(" ", strip=True)

        if not task_info.get("fecha_inicio"):
            task_info["fecha_inicio"] = str(task_row.get("4", "")).strip()
        if not task_info.get("fecha_vencimiento"):
            task_info["fecha_vencimiento"] = str(task_row.get("5", "")).strip()

        if not task_info.get("asignados"):
            assignees_cell = _cell_soup("6")
            if assignees_cell:
                hidden_names = assignees_cell.select_one("span.hide")
                if hidden_names:
                    for name in hidden_names.get_text(" ", strip=True).split(","):
                        clean_name = name.strip()
                        if clean_name and clean_name not in task_info["asignados"]:
                            task_info["asignados"].append(clean_name)

        if not task_info.get("tags"):
            tags_cell = _cell_soup("7")
            if tags_cell:
                tags_text = tags_cell.get_text(" ", strip=True)
                if tags_text:
                    for tag in re.split(r"[,\|]", tags_text):
                        clean_tag = tag.strip()
                        if clean_tag and clean_tag not in task_info["tags"]:
                            task_info["tags"].append(clean_tag)

        if not task_info.get("prioridad"):
            priority_cell = _cell_soup("8")
            if priority_cell:
                priority_link = priority_cell.select_one("a")
                if priority_link:
                    task_info["prioridad"] = priority_link.get_text(" ", strip=True)

        return task_info

    def get_task_details(self, task_id: str) -> Dict[str, Any]:
        """Obtiene detalles completos de una tarea desde /admin/tasks/get_task_data/{taskid}."""
        url = urljoin(self.base_url, f"/admin/tasks/get_task_data/{task_id}")

        task_info = {
            "id": task_id,
            "titulo": "",
            "estado": "",
            "nivel_privacidad": "",
            "descripcion": "",
            "proyecto": "",
            "creador": "",
            "asignados": [],
            "seguidores": [],
            "tags": [],
            "prioridad": "",
            "fecha_inicio": "",
            "fecha_vencimiento": "",
            "recordatorios": [],
            "comentarios": [],
            "archivos_adjuntos": [],
            "lista_verificacion": [],
        }

        try:
            response = self._request("GET", url)
            html = response.text
            soup = BeautifulSoup(html, "html.parser")

            def clean_text(value: Any) -> str:
                if value is None:
                    return ""
                return re.sub(r"\s+", " ", str(value)).strip()

            def add_unique(target: List[str], value: str) -> None:
                cleaned = clean_text(value)
                if cleaned and cleaned not in target:
                    target.append(cleaned)

            header = soup.select_one(".modal-header.task-single-header")
            title_element = soup.select_one("h4.modal-title")
            if title_element:
                title_text = title_element.find(string=True, recursive=False)
                task_info["titulo"] = (
                    clean_text(title_text)
                    if title_text
                    else clean_text(title_element.get_text(" ", strip=True))
                )

                status_label = title_element.select_one("span.label")
                if status_label:
                    task_info["estado"] = clean_text(status_label.get_text(" ", strip=True))

            if header:
                privacy_label = header.select_one("p .tw-font-medium")
                if privacy_label:
                    task_info["nivel_privacidad"] = clean_text(privacy_label.get_text(" ", strip=True))

            if not task_info["nivel_privacidad"]:
                if "make_task_public" in html:
                    task_info["nivel_privacidad"] = "Tarea privada"
                elif "make_task_private" in html:
                    task_info["nivel_privacidad"] = "Tarea pública"
                else:
                    task_info["nivel_privacidad"] = "Tarea pública"

            creator_el = soup.select_one(".task-info-created .tw-font-normal")
            if creator_el:
                task_info["creador"] = clean_text(creator_el.get_text(" ", strip=True))

            project_el = soup.select_one(".task-single-related-wrapper a")
            if project_el:
                task_info["proyecto"] = clean_text(project_el.get_text(" ", strip=True))

            desc_el = soup.select_one("#task_view_description")
            if desc_el:
                description = clean_text(desc_el.get_text(" ", strip=True))
                if "no tiene descripción" not in description.lower():
                    task_info["descripcion"] = description

            start_el = soup.select_one("#task-single-startdate")
            if start_el:
                task_info["fecha_inicio"] = clean_text(start_el.get("value", ""))

            due_el = soup.select_one("#task-single-duedate")
            if due_el:
                task_info["fecha_vencimiento"] = clean_text(due_el.get("value", ""))

            status_trigger = soup.select_one(".task-menu-status .trigger")
            if status_trigger and not task_info["estado"]:
                task_info["estado"] = clean_text(status_trigger.get_text(" ", strip=True))

            priority_trigger = soup.select_one(".task-menu-priority .trigger")
            if priority_trigger:
                task_info["prioridad"] = clean_text(priority_trigger.get_text(" ", strip=True))

            tags_input = soup.select_one("#taskTags")
            if tags_input:
                raw_tags = clean_text(tags_input.get("value", ""))
                if raw_tags:
                    for tag in re.split(r"\s*,\s*", raw_tags):
                        add_unique(task_info["tags"], tag)

            for user in soup.select(".task-user"):
                name = clean_text(user.get("data-title", ""))
                if not name:
                    profile_link = user.select_one("a[href*='/admin/profile/']")
                    if profile_link:
                        name = clean_text(profile_link.get_text(" ", strip=True))

                if not name:
                    continue

                remove_link = user.select_one("a.remove-task-user")
                onclick = remove_link.get("onclick", "") if remove_link else ""

                if "remove_follower" in onclick:
                    add_unique(task_info["seguidores"], name)
                elif "remove_assignee" in onclick:
                    add_unique(task_info["asignados"], name)

            if not soup.find(string=re.compile(r"No hay recordatorios", re.I)):
                for reminder in soup.select(".task-reminder, .reminder-item, [id^='reminder-']"):
                    reminder_text = clean_text(reminder.get_text(" ", strip=True))
                    if reminder_text:
                        add_unique(task_info["recordatorios"], reminder_text)

            for comment in soup.select(".task-comment"):
                comment_info = {
                    "autor": "",
                    "fecha": "",
                    "contenido": "",
                    "archivos_adjuntos": [],
                }

                author_el = comment.select_one(".mleft40 > a[href*='/admin/profile/']")
                if not author_el:
                    author_el = comment.select_one("a[href*='/admin/profile/']")
                if author_el:
                    comment_info["autor"] = clean_text(author_el.get_text(" ", strip=True))

                date_el = comment.select_one(".task-date-as-comment-id .text-has-action")
                if date_el:
                    comment_info["fecha"] = clean_text(
                        date_el.get("data-title") or date_el.get_text(" ", strip=True)
                    )

                content_el = comment.select_one(".comment-content")
                if content_el:
                    comment_info["contenido"] = clean_text(content_el.get_text(" ", strip=True))

                for link in comment.select("a[href]"):
                    href = link.get("href", "")
                    if not any(token in href for token in ["/uploads/", "/download/file/", "taskattachment"]):
                        continue
                    file_url = urljoin(self.base_url, href)
                    file_name = clean_text(link.get_text(" ", strip=True))
                    if not file_name:
                        file_name = clean_text(file_url.split("/")[-1].split("?", 1)[0])
                    comment_info["archivos_adjuntos"].append(
                        {"nombre": file_name or "archivo", "url": file_url}
                    )

                if (
                    comment_info["autor"]
                    or comment_info["contenido"]
                    or comment_info["archivos_adjuntos"]
                ):
                    task_info["comentarios"].append(comment_info)

            existing_urls = set()
            for attachment in task_info["archivos_adjuntos"]:
                existing_urls.add(attachment.get("url", ""))

            for link in soup.select("a[href]"):
                href = link.get("href", "")
                if not href:
                    continue
                if link.find_parent(class_="task-comment"):
                    continue
                if not any(token in href for token in ["/uploads/", "/download/file/", "taskattachment"]):
                    continue

                file_url = urljoin(self.base_url, href)
                if file_url in existing_urls:
                    continue

                file_name = clean_text(link.get_text(" ", strip=True))
                if not file_name:
                    file_name = clean_text(file_url.split("/")[-1].split("?", 1)[0])

                task_info["archivos_adjuntos"].append(
                    {"nombre": file_name or "archivo", "url": file_url}
                )
                existing_urls.add(file_url)

            for item in soup.select("#checklist-items .checklist"):
                checklist_text = ""

                textarea = item.select_one("textarea[name='checklist-description']")
                if textarea:
                    checklist_text = clean_text(
                        textarea.get_text(" ", strip=True) or textarea.get("value", "")
                    )

                if not checklist_text:
                    hidden_text = item.select_one(".checkbox label .hide")
                    if hidden_text:
                        checklist_text = clean_text(hidden_text.get_text(" ", strip=True))

                checkbox = item.select_one("input[name='checklist-box']")
                is_checked = bool(checkbox and checkbox.has_attr("checked"))

                if checklist_text:
                    task_info["lista_verificacion"].append(
                        {"texto": checklist_text, "completado": is_checked}
                    )

            return task_info

        except Exception as e:
            print(f"  ✗ Error obteniendo/procesando tarea #{task_id}: {str(e)}")
            return task_info

    def scrape_all(self, limit: Optional[int] = None, only_my_tasks: bool = True) -> None:
        """Scrapea todas las tareas disponibles."""
        tasks_list = self.get_all_tasks(only_my_tasks=only_my_tasks)

        if not tasks_list:
            print("No se encontraron tareas para scrapear")
            return

        if limit:
            tasks_list = tasks_list[:limit]

        total = len(tasks_list)
        print(f"\n📋 Total de tareas a procesar: {total}")
        print("=" * 70)

        for idx, task in enumerate(tasks_list, 1):
            task_id = task["id"]
            print(f"\n[{idx}/{total}] Procesando tarea #{task_id}")
            print("-" * 70)

            try:
                task_info = self.get_task_details(task_id)
                task_info = self._apply_table_row_fallback(task_info, task.get("raw_data"))

                if task_info["titulo"]:
                    self.tasks.append(task_info)
                    print(f"✅ Tarea #{task_id} procesada exitosamente")
                    nombre_corto = (
                        task_info["titulo"][:60] + "..."
                        if len(task_info["titulo"]) > 60
                        else task_info["titulo"]
                    )
                    print(f"   Título: {nombre_corto}")
                    print(f"   Estado: {task_info['estado']}")
                    print(f"   Prioridad: {task_info['prioridad']}")
                else:
                    print(f"⚠️  Tarea #{task_id} - Título no encontrado")

                if idx < total:
                    time.sleep(1)

            except Exception as e:
                print(f"❌ Error procesando tarea #{task_id}: {str(e)}")
                continue

        print()
        print("=" * 70)
        print(f"✓ Scraping completado: {len(self.tasks)}/{total} tareas procesadas")
