# Webdesk Scraper (HTTP)

Scraper en Python para extraer tareas de Webdesk usando endpoints HTTP.

## Estado del proyecto

Esta versión está enfocada únicamente en el flujo HTTP.
No incluye el flujo Selenium legacy.

## Archivos principales

- `run_http_scraper.py`: runner interactivo.
- `http_scraper.py`: lógica de scraping HTTP.
- `auth_helper.py`: obtención y guardado de cookies/CSRF.
- `verify_setup.py`: validación de entorno.
- `requirements.txt`: dependencias.
- `GUIA_HTTP_SCRAPER.md`: guía ampliada.

## Inicio rápido

1. Instalar dependencias:

```bash
pip install -r requirements.txt
```

2. Obtener credenciales (abre navegador y toma cookies + CSRF):

```bash
python auth_helper.py
```

3. Ejecutar scraper:

```bash
python run_http_scraper.py
```

4. Opcional: validar entorno:

```bash
python verify_setup.py
```

## Salida

Los resultados se guardan en `scraped_data/` con timestamp, por ejemplo:

- `scraped_data/tasks_YYYYMMDD_HHMMSS.json`
- `scraped_data/tasks_YYYYMMDD_HHMMSS.csv`
- `scraped_data/tasks_YYYYMMDD_HHMMSS.pdf` (incluye imágenes adjuntas cuando son descargables)

## Uso desde código

```python
import json
from http_scraper import WebdeskHTTPScraper

with open('webdesk_credentials.json', 'r', encoding='utf-8') as f:
    creds = json.load(f)

scraper = WebdeskHTTPScraper()
scraper.setup_session(creds['cookies'], creds['csrf_token'])
scraper.scrape_all(limit=None, only_my_tasks=True)
scraper.save_results(format='json')
scraper.save_results(format='pdf')
scraper.generate_report()
```

## Seguridad

- `webdesk_credentials.json` contiene credenciales sensibles.
- El archivo ya está excluido en `.gitignore`.
- Si sospechas expiración/invalidación, vuelve a ejecutar `python auth_helper.py`.

## Solución de problemas rápida

- Error de dependencias: `pip install -r requirements.txt`
- Error 403/419: renovar credenciales con `python auth_helper.py`
- Verificación general: `python verify_setup.py`
