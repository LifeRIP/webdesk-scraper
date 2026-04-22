# Webdesk Scraper (HTTP)

Scraper en Python para extraer tareas de Webdesk usando endpoints HTTP.

## Archivos principales

* `run_http_scraper.py`: runner interactivo.
* `http_scraper.py`: lógica de scraping HTTP.
* `auth_helper.py`: obtención y guardado de cookies/CSRF.
* `verify_setup.py`: validación de entorno.
* `requirements.txt`: dependencias.

## Inicio rápido

1. Crear y activar un ambiente virtual:

```bash
# Crear entorno
python -m venv venv

# Activar en Linux/Mac
source venv/bin/activate

# Activar en Windows
venv\Scripts\activate
```

2. Instalar dependencias:

```bash
pip install -r requirements.txt
```

3. Obtener credenciales (abre navegador y toma cookies + CSRF):

```bash
python auth_helper.py
```

4. Ejecutar scraper:

```bash
python run_http_scraper.py
```

5. Opcional: validar entorno:

```bash
python verify_setup.py
```

## Salida

Los resultados se guardan en `scraped_data/` con timestamp, por ejemplo:

* `scraped_data/tasks_YYYYMMDD_HHMMSS.json`
* `scraped_data/tasks_YYYYMMDD_HHMMSS.csv`
* `scraped_data/tasks_YYYYMMDD_HHMMSS.pdf` (incluye imágenes adjuntas cuando son descargables)

## Seguridad

* `webdesk_credentials.json` contiene credenciales sensibles.
* El archivo ya está excluido en `.gitignore`.
* Si sospechas expiración/invalidación, vuelve a ejecutar `python auth_helper.py`.

## Solución de problemas rápida

* Error de dependencias: `pip install -r requirements.txt`
* Error 403/419: renovar credenciales con `python auth_helper.py`
* Verificación general: `python verify_setup.py`
