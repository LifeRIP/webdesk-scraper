"""
Webdesk HTTP Scraper - Uses direct API endpoints
Este scraper usa peticiones HTTP directas a los endpoints de Webdesk
para obtener información de tareas de manera más confiable y eficiente

Endpoints utilizados:
- POST /admin/tasks/table - Obtiene lista de todas las tareas en formato JSON
- GET /admin/tasks/get_task_data/{taskid} - Obtiene detalles completos de una tarea en HTML
"""

import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup


if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')


class WebdeskHTTPScraper:
    """
    Scraper de Webdesk usando peticiones HTTP directas a los endpoints de la API
    """
    
    def __init__(self, base_url: str = "https://webdesk.webcloster.com"):
        """
        Inicializa el scraper HTTP
        
        Args:
            base_url: URL base de Webdesk (por defecto: https://webdesk.webcloster.com)
        """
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
        
        # Headers por defecto para las peticiones
        self.default_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'Accept-Language': 'es-ES,es;q=0.9',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'X-Requested-With': 'XMLHttpRequest',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
            'Origin': self.base_url,
            'Referer': f'{self.base_url}/admin/',
        }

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
            'draw': str(draw),
            'order[0][column]': '5',
            'order[0][dir]': 'asc',
            'start': str(start),
            'length': str(length),
            'search[value]': '',
            'search[regex]': 'false',
            'last_order_identifier': 'tasks',
        }

        if only_my_tasks:
            payload['my_tasks'] = '1'

        # Estructura de columnas enviada por DataTables en Webdesk.
        for idx in range(9):
            payload[f'columns[{idx}][data]'] = str(idx)
            payload[f'columns[{idx}][name]'] = ''
            payload[f'columns[{idx}][searchable]'] = 'false' if idx == 0 else 'true'
            payload[f'columns[{idx}][orderable]'] = 'false' if idx == 0 else 'true'
            payload[f'columns[{idx}][search][value]'] = ''
            payload[f'columns[{idx}][search][regex]'] = 'false'

        return payload

    def _build_session(self, trust_env: bool) -> requests.Session:
        session = requests.Session()
        session.trust_env = trust_env
        for key, value in self.session.cookies.items():
            session.cookies.set(key, value, domain='webdesk.webcloster.com', path='/')
        headers = self.default_headers.copy()
        if self.csrf_token:
            headers['X-CSRF-Token'] = self.csrf_token
        session.headers.update(headers)
        return session

    def _sync_csrf_from_dashboard(self) -> None:
        dashboard_url = urljoin(self.base_url, "/admin/")
        response = self._request('GET', dashboard_url)
        html = response.text

        match = re.search(r'var\s+csrfData\s*=\s*(\{.*?\})\s*;', html, re.DOTALL)
        if not match:
            return

        try:
            csrf_data = json.loads(match.group(1))
            self.csrf_token_name = csrf_data.get('token_name', self.csrf_token_name)
            formatted = csrf_data.get('formatted', {})
            if self.csrf_token_name in formatted:
                self.csrf_token = formatted[self.csrf_token_name]

                headers = self.default_headers.copy()
                headers['X-CSRF-Token'] = self.csrf_token
                self.session.headers.update(headers)
                self.proxy_fallback_session = self._build_session(trust_env=False)
        except Exception:
            return

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        kwargs.setdefault('timeout', 30)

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
                if getattr(exc, 'response', None) is not None and exc.response.status_code == 419:
                    last_response = exc.response
                    continue
                if session is sessions[-1]:
                    raise

        if last_response is not None and last_response.status_code == 419:
            raise requests.exceptions.HTTPError(
                f'419 Client Error: proxy reauthentication required for url: {url}',
                response=last_response,
            )
        if last_error is not None:
            raise last_error
        raise requests.exceptions.RequestException(f'Unable to complete request to {url}')
        
    def setup_session(self, cookies: Dict[str, str], csrf_token: str):
        """
        Configura la sesión con cookies y token CSRF
        
        Args:
            cookies: Diccionario con las cookies (autologin, sp_session, csrf_cookie_name)
            csrf_token: Token CSRF obtenido de la página de login
        """
        # Agregar cookies a la sesión
        for key, value in cookies.items():
            self.session.cookies.set(key, value, domain='webdesk.webcloster.com', path='/')
        
        # Guardar el token CSRF
        self.csrf_token = csrf_token
        
        # Agregar token CSRF a los headers
        headers = self.default_headers.copy()
        headers['X-CSRF-Token'] = csrf_token
        self.session.headers.update(headers)
        self.proxy_fallback_session = self._build_session(trust_env=False)
        
        print("✓ Sesión configurada correctamente")
        
    def get_all_tasks(self, only_my_tasks: bool = True) -> List[Dict[str, Any]]:
        """
        Obtiene lista de todas las tareas desde el endpoint /admin/tasks/table

        Args:
            only_my_tasks: Si True, solo trae las tareas del usuario (my_tasks=1)
        
        Returns:
            Lista de diccionarios con información de tareas
        """
        scope_label = 'mis tareas' if only_my_tasks else 'todas las tareas'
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
            # Realizar petición POST
            response = self._request('POST', url, data=payload)
            
            # Parsear respuesta JSON
            data = response.json()
            
            # Extraer array de datos
            tasks_data = data.get('aaData', [])
            
            print(f"✓ Se obtuvieron {len(tasks_data)} tareas")
            
            # Procesar cada fila de la tabla
            tasks_list = []
            for task_row in tasks_data:
                # Las filas pueden venir como lista o como dict indexado por columna.
                task_id = None

                if isinstance(task_row, dict):
                    cell = task_row.get('1', '')
                    match = re.search(r'/admin/tasks/view/(\d+)', cell)
                    if match:
                        task_id = match.group(1)
                    elif cell:
                        match = re.search(r'>(\d+)<', cell)
                        if match:
                            task_id = match.group(1)
                elif isinstance(task_row, list) and len(task_row) >= 2:
                    task_id = str(task_row[1])

                if task_id:
                    tasks_list.append({
                        'id': task_id,
                        'raw_data': task_row,
                    })
            
            print(f"  → Primeras 5 tareas: {', '.join(t['id'] for t in tasks_list[:5])}" if tasks_list else "  → Sin tareas")
            
            return tasks_list
            
        except requests.exceptions.RequestException as e:
            print(f"✗ Error obteniendo lista de tareas: {str(e)}")
            if hasattr(e.response, 'text'):
                print(f"  Respuesta: {e.response.text[:200]}")
            return []
        except Exception as e:
            print(f"✗ Error procesando respuesta: {str(e)}")
            return []

    def _apply_table_row_fallback(self, task_info: Dict[str, Any], task_row: Any) -> Dict[str, Any]:
        """Completa campos faltantes usando la fila resumida de DataTables."""
        if not isinstance(task_row, dict):
            return task_info

        def _cell_soup(key: str) -> Optional[BeautifulSoup]:
            cell = task_row.get(key, '')
            if not cell:
                return None
            return BeautifulSoup(str(cell), 'html.parser')

        # Título/proyecto desde columna de nombre/relación.
        name_cell = _cell_soup('2')
        if name_cell:
            if not task_info.get('titulo'):
                title_link = name_cell.select_one('a.main-tasks-table-href-name')
                if title_link:
                    task_info['titulo'] = title_link.get_text(' ', strip=True)
            if not task_info.get('proyecto'):
                related_link = name_cell.select_one('a.task-table-related')
                if related_link:
                    task_info['proyecto'] = related_link.get_text(' ', strip=True)

        # Estado desde columna de estado.
        if not task_info.get('estado'):
            status_cell = _cell_soup('3')
            if status_cell:
                status_link = status_cell.select_one('a')
                if status_link:
                    task_info['estado'] = status_link.get_text(' ', strip=True)

        # Fechas desde columnas 4 y 5.
        if not task_info.get('fecha_inicio'):
            task_info['fecha_inicio'] = str(task_row.get('4', '')).strip()
        if not task_info.get('fecha_vencimiento'):
            task_info['fecha_vencimiento'] = str(task_row.get('5', '')).strip()

        # Asignados desde columna de avatars (span.hide).
        if not task_info.get('asignados'):
            assignees_cell = _cell_soup('6')
            if assignees_cell:
                hidden_names = assignees_cell.select_one('span.hide')
                if hidden_names:
                    for name in hidden_names.get_text(' ', strip=True).split(','):
                        clean_name = name.strip()
                        if clean_name and clean_name not in task_info['asignados']:
                            task_info['asignados'].append(clean_name)

        # Etiquetas desde columna 7 (si existe texto).
        if not task_info.get('tags'):
            tags_cell = _cell_soup('7')
            if tags_cell:
                tags_text = tags_cell.get_text(' ', strip=True)
                if tags_text:
                    for tag in re.split(r'[,\|]', tags_text):
                        clean_tag = tag.strip()
                        if clean_tag and clean_tag not in task_info['tags']:
                            task_info['tags'].append(clean_tag)

        # Prioridad desde columna 8.
        if not task_info.get('prioridad'):
            priority_cell = _cell_soup('8')
            if priority_cell:
                priority_link = priority_cell.select_one('a')
                if priority_link:
                    task_info['prioridad'] = priority_link.get_text(' ', strip=True)

        return task_info
            
    def get_task_details(self, task_id: str) -> Dict[str, Any]:
        """
        Obtiene detalles completos de una tarea desde el endpoint /admin/tasks/get_task_data/{taskid}
        
        Args:
            task_id: ID de la tarea
            
        Returns:
            Diccionario con detalles completos de la tarea
        """
        url = urljoin(self.base_url, f"/admin/tasks/get_task_data/{task_id}")
        
        task_info = {
            'id': task_id,
            'titulo': '',
            'estado': '',
            'nivel_privacidad': '',
            'descripcion': '',
            'proyecto': '',
            'creador': '',
            'asignados': [],
            'seguidores': [],
            'tags': [],
            'prioridad': '',
            'fecha_inicio': '',
            'fecha_vencimiento': '',
            'recordatorios': [],
            'comentarios': [],
            'archivos_adjuntos': [],
            'lista_verificacion': []
        }
        
        try:
            # Realizar petición GET
            response = self._request('GET', url)
            
            # Parsear HTML
            html = response.text
            soup = BeautifulSoup(html, 'html.parser')

            def clean_text(value: Any) -> str:
                if value is None:
                    return ''
                return re.sub(r'\s+', ' ', str(value)).strip()

            def add_unique(target: List[str], value: str) -> None:
                cleaned = clean_text(value)
                if cleaned and cleaned not in target:
                    target.append(cleaned)

            # ----- HEADER -----
            header = soup.select_one('.modal-header.task-single-header')
            title_element = soup.select_one('h4.modal-title')
            if title_element:
                title_text = title_element.find(string=True, recursive=False)
                task_info['titulo'] = clean_text(title_text) if title_text else clean_text(title_element.get_text(' ', strip=True))

                status_label = title_element.select_one('span.label')
                if status_label:
                    task_info['estado'] = clean_text(status_label.get_text(' ', strip=True))

            if header:
                privacy_label = header.select_one('p .tw-font-medium')
                if privacy_label:
                    task_info['nivel_privacidad'] = clean_text(privacy_label.get_text(' ', strip=True))

            if not task_info['nivel_privacidad']:
                if 'make_task_public' in html:
                    task_info['nivel_privacidad'] = 'Tarea privada'
                elif 'make_task_private' in html:
                    task_info['nivel_privacidad'] = 'Tarea pública'
                else:
                    task_info['nivel_privacidad'] = 'Tarea pública'

            # ----- DATOS PRINCIPALES -----
            creator_el = soup.select_one('.task-info-created .tw-font-normal')
            if creator_el:
                task_info['creador'] = clean_text(creator_el.get_text(' ', strip=True))

            project_el = soup.select_one('.task-single-related-wrapper a')
            if project_el:
                task_info['proyecto'] = clean_text(project_el.get_text(' ', strip=True))

            desc_el = soup.select_one('#task_view_description')
            if desc_el:
                description = clean_text(desc_el.get_text(' ', strip=True))
                if 'no tiene descripción' not in description.lower():
                    task_info['descripcion'] = description

            start_el = soup.select_one('#task-single-startdate')
            if start_el:
                task_info['fecha_inicio'] = clean_text(start_el.get('value', ''))

            due_el = soup.select_one('#task-single-duedate')
            if due_el:
                task_info['fecha_vencimiento'] = clean_text(due_el.get('value', ''))

            status_trigger = soup.select_one('.task-menu-status .trigger')
            if status_trigger and not task_info['estado']:
                task_info['estado'] = clean_text(status_trigger.get_text(' ', strip=True))

            priority_trigger = soup.select_one('.task-menu-priority .trigger')
            if priority_trigger:
                task_info['prioridad'] = clean_text(priority_trigger.get_text(' ', strip=True))

            tags_input = soup.select_one('#taskTags')
            if tags_input:
                raw_tags = clean_text(tags_input.get('value', ''))
                if raw_tags:
                    for tag in re.split(r'\s*,\s*', raw_tags):
                        add_unique(task_info['tags'], tag)

            # ----- COMERCIALES / SEGUIDORES -----
            for user in soup.select('.task-user'):
                name = clean_text(user.get('data-title', ''))
                if not name:
                    profile_link = user.select_one('a[href*="/admin/profile/"]')
                    if profile_link:
                        name = clean_text(profile_link.get_text(' ', strip=True))

                if not name:
                    continue

                remove_link = user.select_one('a.remove-task-user')
                onclick = remove_link.get('onclick', '') if remove_link else ''

                if 'remove_follower' in onclick:
                    add_unique(task_info['seguidores'], name)
                elif 'remove_assignee' in onclick:
                    add_unique(task_info['asignados'], name)

            # ----- RECORDATORIOS -----
            if not soup.find(string=re.compile(r'No hay recordatorios', re.I)):
                for reminder in soup.select('.task-reminder, .reminder-item, [id^="reminder-"]'):
                    reminder_text = clean_text(reminder.get_text(' ', strip=True))
                    if reminder_text:
                        add_unique(task_info['recordatorios'], reminder_text)

            # ----- COMENTARIOS -----
            for comment in soup.select('.task-comment'):
                comment_info = {
                    'autor': '',
                    'fecha': '',
                    'contenido': '',
                    'archivos_adjuntos': [],
                }

                author_el = comment.select_one('.mleft40 > a[href*="/admin/profile/"]')
                if not author_el:
                    author_el = comment.select_one('a[href*="/admin/profile/"]')
                if author_el:
                    comment_info['autor'] = clean_text(author_el.get_text(' ', strip=True))

                date_el = comment.select_one('.task-date-as-comment-id .text-has-action')
                if date_el:
                    comment_info['fecha'] = clean_text(date_el.get('data-title') or date_el.get_text(' ', strip=True))

                content_el = comment.select_one('.comment-content')
                if content_el:
                    comment_info['contenido'] = clean_text(content_el.get_text(' ', strip=True))

                for link in comment.select('a[href]'):
                    href = link.get('href', '')
                    if not any(token in href for token in ['/uploads/', '/download/file/', 'taskattachment']):
                        continue
                    file_url = urljoin(self.base_url, href)
                    file_name = clean_text(link.get_text(' ', strip=True))
                    if not file_name:
                        file_name = clean_text(file_url.split('/')[-1].split('?')[0])
                    comment_info['archivos_adjuntos'].append({
                        'nombre': file_name or 'archivo',
                        'url': file_url,
                    })

                if comment_info['autor'] or comment_info['contenido'] or comment_info['archivos_adjuntos']:
                    task_info['comentarios'].append(comment_info)

            # ----- ADJUNTOS DE TAREA -----
            existing_urls = set()
            for attachment in task_info['archivos_adjuntos']:
                existing_urls.add(attachment.get('url', ''))

            for link in soup.select('a[href]'):
                href = link.get('href', '')
                if not href:
                    continue
                if link.find_parent(class_='task-comment'):
                    continue
                if not any(token in href for token in ['/uploads/', '/download/file/', 'taskattachment']):
                    continue

                file_url = urljoin(self.base_url, href)
                if file_url in existing_urls:
                    continue

                file_name = clean_text(link.get_text(' ', strip=True))
                if not file_name:
                    file_name = clean_text(file_url.split('/')[-1].split('?')[0])

                task_info['archivos_adjuntos'].append({
                    'nombre': file_name or 'archivo',
                    'url': file_url,
                })
                existing_urls.add(file_url)

            # ----- CHECKLIST -----
            for item in soup.select('#checklist-items .checklist'):
                checklist_text = ''

                textarea = item.select_one('textarea[name="checklist-description"]')
                if textarea:
                    checklist_text = clean_text(textarea.get_text(' ', strip=True) or textarea.get('value', ''))

                if not checklist_text:
                    hidden_text = item.select_one('.checkbox label .hide')
                    if hidden_text:
                        checklist_text = clean_text(hidden_text.get_text(' ', strip=True))

                checkbox = item.select_one('input[name="checklist-box"]')
                is_checked = bool(checkbox and checkbox.has_attr('checked'))

                if checklist_text:
                    task_info['lista_verificacion'].append({
                        'texto': checklist_text,
                        'completado': is_checked,
                    })
            
            return task_info
            
        except requests.exceptions.RequestException as e:
            print(f"  ✗ Error obteniendo detalles de tarea #{task_id}: {str(e)}")
            return task_info
        except Exception as e:
            print(f"  ✗ Error procesando detalles: {str(e)}")
            return task_info
            
    def scrape_all(self, limit: Optional[int] = None, only_my_tasks: bool = True):
        """
        Scrapea todas las tareas
        
        Args:
            limit: Número máximo de tareas a scrapear (None = todas)
            only_my_tasks: Si True, solo scrapea las tareas del usuario actual
        """
        # Obtener lista de tareas
        tasks_list = self.get_all_tasks(only_my_tasks=only_my_tasks)
        
        if not tasks_list:
            print("No se encontraron tareas para scrapear")
            return
        
        # Limitar si es necesario
        if limit:
            tasks_list = tasks_list[:limit]
        
        total = len(tasks_list)
        print(f"\n📋 Total de tareas a procesar: {total}")
        print("=" * 70)
        
        for idx, task in enumerate(tasks_list, 1):
            task_id = task['id']
            print(f"\n[{idx}/{total}] Procesando tarea #{task_id}")
            print("-" * 70)
            
            try:
                # Obtener detalles completos
                task_info = self.get_task_details(task_id)
                task_info = self._apply_table_row_fallback(task_info, task.get('raw_data'))
                
                if task_info['titulo']:
                    self.tasks.append(task_info)
                    print(f"✅ Tarea #{task_id} procesada exitosamente")
                    nombre_corto = task_info['titulo'][:60] + "..." if len(task_info['titulo']) > 60 else task_info['titulo']
                    print(f"   Título: {nombre_corto}")
                    print(f"   Estado: {task_info['estado']}")
                    print(f"   Prioridad: {task_info['prioridad']}")
                else:
                    print(f"⚠️  Tarea #{task_id} - Título no encontrado")
                
                # Pausa entre tareas para no sobrecargar el servidor
                if idx < total:
                    time.sleep(1)
                    
            except Exception as e:
                print(f"❌ Error procesando tarea #{task_id}: {str(e)}")
                continue
        
        print()
        print("=" * 70)
        print(f"✓ Scraping completado: {len(self.tasks)}/{total} tareas procesadas")
        
    def save_results(self, format: str = 'json'):
        """
        Guarda los resultados en archivo
        
        Args:
            format: Formato de salida ('json' o 'csv')
            
        Returns:
            Ruta del archivo guardado
        """
        if not self.tasks:
            print("✗ No hay tareas para guardar")
            return None
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        if format.lower() == 'json':
            output_file = self.output_dir / f"tasks_{timestamp}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(self.tasks, f, ensure_ascii=False, indent=2)
            print(f"\n💾 Resultados guardados en: {output_file}")
            
        elif format.lower() == 'csv':
            import csv
            output_file = self.output_dir / f"tasks_{timestamp}.csv"
            
            # Obtener todas las claves
            all_keys = set()
            for task in self.tasks:
                all_keys.update(task.keys())
            
            with open(output_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=sorted(all_keys))
                writer.writeheader()
                
                for task in self.tasks:
                    # Convertir listas a strings
                    task_copy = task.copy()
                    for key, value in task_copy.items():
                        if isinstance(value, list):
                            task_copy[key] = json.dumps(value, ensure_ascii=False)
                    writer.writerow(task_copy)
            
            print(f"\n💾 Resultados guardados en: {output_file}")
        
        else:
            print(f"✗ Formato no soportado: {format}")
            return None
        
        return output_file
        
    def generate_report(self):
        """Genera un reporte de las tareas scrapeadas"""
        if not self.tasks:
            print("\n⚠️  No hay tareas para generar reporte")
            return
        
        print("\n" + "=" * 70)
        print("📊 REPORTE DE SCRAPING")
        print("=" * 70)
        
        print(f"\n📌 Total de tareas scrapeadas: {len(self.tasks)}")
        
        # Estadísticas por estado
        estados = {}
        for task in self.tasks:
            estado = task.get('estado', 'Sin estado')
            estados[estado] = estados.get(estado, 0) + 1
        
        if estados:
            print("\n📈 Tareas por estado:")
            for estado, count in sorted(estados.items(), key=lambda x: x[1], reverse=True):
                porcentaje = (count / len(self.tasks)) * 100
                print(f"   - {estado}: {count} ({porcentaje:.1f}%)")
        
        # Estadísticas por prioridad
        prioridades = {}
        for task in self.tasks:
            prioridad = task.get('prioridad', 'Sin prioridad')
            prioridades[prioridad] = prioridades.get(prioridad, 0) + 1
        
        if prioridades:
            print("\n🎯 Tareas por prioridad:")
            for prioridad, count in sorted(prioridades.items(), key=lambda x: x[1], reverse=True):
                porcentaje = (count / len(self.tasks)) * 100
                print(f"   - {prioridad}: {count} ({porcentaje:.1f}%)")
        
        # Estadísticas por proyecto
        proyectos = {}
        for task in self.tasks:
            proyecto = task.get('proyecto', 'Sin proyecto')
            if proyecto:
                proyectos[proyecto] = proyectos.get(proyecto, 0) + 1
        
        if proyectos:
            print("\n📁 Tareas por proyecto:")
            for proyecto, count in sorted(proyectos.items(), key=lambda x: x[1], reverse=True)[:10]:
                print(f"   - {proyecto}: {count}")
        
        # Archivos adjuntos
        total_adjuntos = sum(len(task.get('archivos_adjuntos', [])) for task in self.tasks)
        print(f"\n📎 Total de archivos adjuntos: {total_adjuntos}")
        
        # Comentarios
        total_comentarios = sum(len(task.get('comentarios', [])) for task in self.tasks)
        print(f"\n💬 Total de comentarios: {total_comentarios}")
        
        # Asignados
        asignados_set = set()
        for task in self.tasks:
            for asignado in task.get('asignados', []):
                asignados_set.add(asignado)
        print(f"\n👥 Personas asignadas: {len(asignados_set)}")
        
        print("\n" + "=" * 70)


if __name__ == "__main__":
    # Ejemplo de uso
    print("Webdesk HTTP Scraper")
    print("=" * 70)
    
    # Crear instancia del scraper
    scraper = WebdeskHTTPScraper()
    
    # IMPORTANTE: Necesitas proporcionar dos cosas:
    # 1. Las cookies de sesión (autologin, sp_session, csrf_cookie_name)
    # 2. El token CSRF
    
    # Puedes obtenerlas:
    # - En el navegador (DevTools -> Application -> Cookies)
    # - O pasar cookies_file con ruta a un archivo JSON con las cookies
    
    print("\n⚠️  CONFIGURACIÓN REQUERIDA:")
    print("  Necesitas configurar las cookies de sesión y token CSRF")
    print("  Ver el archivo requirements.txt para instalar dependencias")
    print("\n  Ejemplo de uso:")
    print("  >>> cookies = {'autologin': 'token', 'sp_session': 'session', 'csrf_token': 'csrf'}")
    print("  >>> scraper.setup_session(cookies, 'CSRF_TOKEN')")
    print("  >>> scraper.scrape_all(limit=None)  # None = todas las tareas")
    print("  >>> scraper.save_results(format='json')")
    print("  >>> scraper.generate_report()")
