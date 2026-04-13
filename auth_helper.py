"""
Script de ayuda para configurar autenticación en Webdesk Scraper

Pasos:
1. Ejecuta este script
2. Se abrirá una ventana del navegador Chrome
3. Inicia sesión en Webdesk
4. El script guardará automáticamente las cookies y token CSRF
5. Puedes usar este token para ejecutar el scraper
"""

import json
import argparse
import os
import re
import sys
import time
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager


if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')


class AuthenticationHelper:
    """Ayuda a obtener cookies y token CSRF de Webdesk"""
    
    def __init__(self, base_url: str = "https://webdesk.webcloster.com", debug: bool = False):
        self.base_url = base_url
        self.driver = None
        self.credentials_file = Path("webdesk_credentials.json")
        self.debug = debug
        self.csrf_token_name = "csrf_token_name"

    def _debug_print(self, message: str):
        if self.debug:
            print(f"    [debug] {message}")

    def _extract_csrf_token(self, cookies_dict: dict) -> tuple:
        """
        Intenta extraer el CSRF token usando múltiples estrategias.

        Returns:
            Tupla (token, source)
        """
        if not self.driver:
            return None, "driver no disponible"

        page_source = self.driver.page_source or ""
        self._debug_print(f"URL actual: {self.driver.current_url}")

        # 1) Estrategia principal: leer objeto global csrfData del navegador.
        try:
            csrf_data = self.driver.execute_script(
                "return (typeof csrfData !== 'undefined') ? csrfData : null;"
            )
            if isinstance(csrf_data, dict):
                token_name = csrf_data.get("token_name")
                formatted = csrf_data.get("formatted") or {}
                hash_value = csrf_data.get("hash")

                if token_name:
                    self.csrf_token_name = token_name

                if token_name and isinstance(formatted, dict):
                    token = formatted.get(token_name)
                    if token:
                        return token, f"window.csrfData.formatted[{token_name}]"

                if hash_value:
                    return hash_value, "window.csrfData.hash"

                self._debug_print("csrfData existe, pero no trajo token usable")
        except Exception as e:
            self._debug_print(f"No se pudo leer window.csrfData: {str(e)}")

        # 2) Buscar inputs hidden con csrf en el nombre.
        try:
            csrf_inputs = self.driver.find_elements(By.CSS_SELECTOR, "input[name*='csrf']")
            self._debug_print(f"Inputs csrf encontrados: {len(csrf_inputs)}")
            for input_el in csrf_inputs:
                input_name = (input_el.get_attribute("name") or "").strip()
                input_value = (input_el.get_attribute("value") or "").strip()
                if input_name and input_value:
                    if "token" in input_name.lower() or "csrf" in input_name.lower():
                        self.csrf_token_name = input_name
                    return input_value, f"input[name='{input_name}']"
        except Exception as e:
            self._debug_print(f"No se pudieron inspeccionar inputs csrf: {str(e)}")

        # 3) Buscar meta tags csrf.
        try:
            csrf_meta_elements = self.driver.find_elements(By.CSS_SELECTOR, "meta[name*='csrf']")
            self._debug_print(f"Meta csrf encontrados: {len(csrf_meta_elements)}")
            for meta_el in csrf_meta_elements:
                meta_name = (meta_el.get_attribute("name") or "").strip()
                meta_content = (meta_el.get_attribute("content") or "").strip()
                if meta_content:
                    return meta_content, f"meta[name='{meta_name}']"
        except Exception as e:
            self._debug_print(f"No se pudieron inspeccionar metatags csrf: {str(e)}")

        # 4) Buscar csrfData en el HTML como fallback.
        csrf_data_match = re.search(r"var\s+csrfData\s*=\s*(\{.*?\})\s*;", page_source, re.DOTALL)
        if csrf_data_match:
            csrf_data_raw = csrf_data_match.group(1)
            self._debug_print("Encontrado bloque csrfData en page_source")
            try:
                csrf_data = json.loads(csrf_data_raw)
                token_name = csrf_data.get("token_name")
                formatted = csrf_data.get("formatted") or {}
                hash_value = csrf_data.get("hash")

                if token_name:
                    self.csrf_token_name = token_name

                if token_name and isinstance(formatted, dict):
                    token = formatted.get(token_name)
                    if token:
                        return token, f"page_source.csrfData.formatted[{token_name}]"

                if hash_value:
                    return hash_value, "page_source.csrfData.hash"
            except json.JSONDecodeError as e:
                self._debug_print(f"csrfData no parseó como JSON: {str(e)}")

        # 5) Patrones JS comunes.
        js_patterns = [
            (r"X-CSRF-Token['\"]?\s*[:=]\s*['\"]([^'\"]+)['\"]", "patrón JS X-CSRF-Token"),
            (r"csrf_token['\"]?\s*[:=]\s*['\"]([^'\"]+)['\"]", "patrón JS csrf_token"),
            (r"csrf['\"]?\s*[:=]\s*['\"]([a-zA-Z0-9]+)['\"]", "patrón JS csrf"),
        ]
        for pattern, label in js_patterns:
            match = re.search(pattern, page_source, re.IGNORECASE)
            if match:
                return match.group(1), label

        # 6) Fallback final: cookie csrf_cookie_name.
        cookie_csrf = cookies_dict.get("csrf_cookie_name")
        if cookie_csrf:
            return cookie_csrf, "cookie csrf_cookie_name"

        # Debug contextual cuando no se encuentra nada.
        self._debug_print(f"Cookies disponibles: {', '.join(sorted(cookies_dict.keys()))}")
        csrf_occurrences = len(re.findall(r"csrf", page_source, re.IGNORECASE))
        self._debug_print(f"Coincidencias de 'csrf' en HTML: {csrf_occurrences}")

        if csrf_occurrences > 0:
            idx = page_source.lower().find("csrf")
            snippet = page_source[max(0, idx - 120): idx + 240]
            snippet = re.sub(r"\s+", " ", snippet)
            self._debug_print(f"Snippet HTML: {snippet}")

        return None, "no encontrado"
        
    def init_driver(self):
        """Inicializa el driver de Selenium"""
        print("🔧 Inicializando navegador Chrome...")
        
        chrome_options = Options()
        chrome_options.add_argument("--start-maximized")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=chrome_options)
        self.driver.implicitly_wait(10)
        
        print("✓ Navegador inicializado")
        
    def close_driver(self):
        """Cierra el navegador"""
        if self.driver:
            print("\n🔒 Cerrando navegador...")
            self.driver.quit()
            print("✓ Navegador cerrado")
            
    def get_credentials(self):
        """
        Abre el navegador, espera login y obtiene credenciales
        
        Returns:
            Tupla (cookies, csrf_token) o (None, None) si falló
        """
        self.init_driver()
        
        try:
            # Abrir página de login
            print(f"\n🌐 Abriendo {self.base_url}/admin/")
            self.driver.get(f"{self.base_url}/admin/")
            
            print("\n⏳ Por favor, inicia sesión en Webdesk...")
            print("   Esperando que cargue el dashboard...")
            
            # Esperar a que el usuario inicie sesión
            WebDriverWait(self.driver, 600).until(
                EC.presence_of_element_located((By.XPATH, "//*[contains(text(), 'Tablero') or contains(text(), 'Dashboard')]"))
            )
            
            print("✓ Sesión iniciada correctamente")
            
            # Esperar un poco más antes de extraer cookies
            time.sleep(3)

            # Esperar a que termine la carga del documento y, si existe,
            # a que se exponga csrfData en el contexto JS.
            try:
                WebDriverWait(self.driver, 15).until(
                    lambda d: d.execute_script("return document.readyState") == "complete"
                )
                self._debug_print("document.readyState == complete")
            except Exception:
                self._debug_print("Timeout esperando document.readyState == complete")

            try:
                WebDriverWait(self.driver, 8).until(
                    lambda d: d.execute_script("return typeof csrfData !== 'undefined';") is True
                )
                self._debug_print("csrfData disponible en window")
            except Exception:
                self._debug_print("csrfData no apareció dentro del timeout")
            
            # Obtener todas las cookies
            cookies_list = self.driver.get_cookies()
            cookies_dict = {}
            
            print("\n🔍 Extrayendo cookies...")
            for cookie in cookies_list:
                cookies_dict[cookie['name']] = cookie['value']
                if cookie['name'] in ['autologin', 'sp_session', 'csrf_cookie_name']:
                    print(f"  ✓ {cookie['name']}")
            required_cookies = {'sp_session', 'csrf_cookie_name'}
            missing_required = required_cookies.difference(cookies_dict.keys())
            if missing_required:
                self._debug_print(f"Cookies requeridas no encontradas: {', '.join(sorted(missing_required))}")

            if 'autologin' not in cookies_dict:
                self._debug_print("Cookie opcional ausente: autologin")
            
            csrf_token, csrf_source = self._extract_csrf_token(cookies_dict)
            if csrf_token:
                print(f"  ✓ CSRF Token ({csrf_source})")
            
            if not csrf_token:
                print("  ⚠️  No se pudo obtener el token CSRF automáticamente")
                if not self.debug:
                    print("     Tip: ejecuta con --debug para ver trazas detalladas")
                print("     Puedes buscarlo en DevTools (Application -> Cookies -> csrf_token)")
                csrf_token = input("     Ingresa el CSRF Token: ").strip()
            
            return cookies_dict, csrf_token
            
        except Exception as e:
            print(f"❌ Error: {str(e)}")
            return None, None
        finally:
            self.close_driver()
            
    def save_credentials(self, cookies: dict, csrf_token: str):
        """
        Guarda las credenciales en un archivo JSON
        
        Args:
            cookies: Diccionario de cookies
            csrf_token: Token CSRF
        """
        credentials = {
            'cookies': cookies,
            'csrf_token': csrf_token,
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
            'base_url': self.base_url
        }
        
        with open(self.credentials_file, 'w') as f:
            json.dump(credentials, f, indent=2)
        
        print(f"\n💾 Credenciales guardadas en: {self.credentials_file}")
        
    def load_credentials(self) -> tuple:
        """
        Carga las credenciales guardadas
        
        Returns:
            Tupla (cookies, csrf_token) o (None, None) si no existen
        """
        if not self.credentials_file.exists():
            return None, None
        
        try:
            with open(self.credentials_file, 'r') as f:
                data = json.load(f)
            
            print(f"✓ Credenciales cargadas desde: {self.credentials_file}")
            print(f"  Guardadas el: {data.get('timestamp', 'N/A')}")
            
            return data['cookies'], data['csrf_token']
        except Exception as e:
            print(f"✗ Error cargando credenciales: {str(e)}")
            return None, None


def main():
    """Función principal"""
    parser = argparse.ArgumentParser(description="Autenticación Webdesk para scraper HTTP")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Muestra trazas de depuración para la extracción de CSRF",
    )
    args = parser.parse_args()

    debug_mode = args.debug or os.getenv("WEBDESK_AUTH_DEBUG", "0") == "1"

    print("=" * 70)
    print("🔐 Webdesk Scraper - Herramienta de Autenticación")
    print("=" * 70)

    if debug_mode:
        print("[debug] Modo debug activado")
    
    helper = AuthenticationHelper(debug=debug_mode)
    
    # Verificar si ya existen credenciales guardadas
    cookies, csrf_token = helper.load_credentials()
    
    if cookies and csrf_token:
        print("\nEncontradas credenciales previas.")
        opcion = input("¿Deseas usar las credenciales guardadas? (s/n): ").strip().lower()
        
        if opcion == 's':
            print("\n✓ Usando credenciales guardadas")
            return cookies, csrf_token
    
    print("\n🔄 Obteniendo nuevas credenciales...")
    print("\nNecesitaremos:")
    print("1. Abrir el navegador")
    print("2. Que inities sesión en Webdesk")
    print("3. El script extrae automáticamente cookies y token")
    
    opcion = input("\n¿Continuar? (s/n): ").strip().lower()
    if opcion != 's':
        print("Cancelado")
        return None, None
    
    # Obtener nuevas credenciales
    cookies, csrf_token = helper.get_credentials()
    
    if cookies and csrf_token:
        # Guardar credenciales
        helper.save_credentials(cookies, csrf_token)
        
        print("\n" + "=" * 70)
        print("✅ Autenticación completada exitosamente")
        print("=" * 70)
        
        return cookies, csrf_token
    else:
        print("\n❌ No se pudo obtener las credenciales")
        return None, None


if __name__ == "__main__":
    cookies, csrf_token = main()
    
    if cookies and csrf_token:
        print("\nNuevos pasos:")
        print("1. Usa el archivo 'http_scraper.py' para scrapear")
        print("2. O ejecuta: python run_http_scraper.py")
    else:
        print("\n✗ Por favor, intenta de nuevo")
