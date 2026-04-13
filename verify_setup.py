#!/usr/bin/env python
"""
Verificador del entorno - Confirma que todo está configurado correctamente
para ejecutar el HTTP Scraper

Ejecutar: python verify_setup.py
"""

import sys
from pathlib import Path


if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

def print_section(title):
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)

def check_python_version():
    """Verifica versión de Python"""
    print_section("1. Verificando versión de Python")
    
    version = sys.version_info
    print(f"   Versión: Python {version.major}.{version.minor}.{version.micro}")
    
    if version.major >= 3 and version.minor >= 8:
        print("   ✓ Versión compatible")
        return True
    else:
        print("   ✗ Se requiere Python 3.8 o superior")
        return False

def check_dependencies():
    """Verifica que estén instaladas las dependencias"""
    print_section("2. Verificando dependencias instaladas")
    
    required = {
        'requests': 'Peticiones HTTP',
        'bs4': 'BeautifulSoup - Parsing HTML',
        'selenium': 'Selenium WebDriver',
        'webdriver_manager': 'Gestor de ChromeDriver',
        'reportlab': 'Generación de PDF',
    }
    
    missing = []
    
    for module, description in required.items():
        try:
            __import__(module)
            print(f"   ✓ {module:20} ({description})")
        except ImportError:
            print(f"   ✗ {module:20} ({description}) - NO INSTALADO")
            missing.append(module)
    
    if missing:
        print(f"\n   Para instalar: pip install {' '.join(missing)}")
        return False
    
    return True

def check_files():
    """Verifica que existan los archivos necesarios"""
    print_section("3. Verificando archivos del proyecto")
    
    required_files = {
        'http_scraper.py': 'Scraper HTTP principal',
        'auth_helper.py': 'Herramienta de autenticación',
        'run_http_scraper.py': 'Script de ejecución',
        'requirements.txt': 'Dependencias del proyecto',
    }
    
    missing = []
    base_dir = Path(__file__).parent
    
    for filename, description in required_files.items():
        filepath = base_dir / filename
        if filepath.exists():
            size = filepath.stat().st_size
            print(f"   ✓ {filename:25} ({description}) - {size} bytes")
        else:
            print(f"   ✗ {filename:25} ({description}) - NO ENCONTRADO")
            missing.append(filename)
    
    if missing:
        print(f"\n   Faltan archivos: {', '.join(missing)}")
        return False
    
    return True

def check_directories():
    """Verifica que existan los directorios necesarios"""
    print_section("4. Verificando directorios")
    
    required_dirs = {
        'scraped_data': 'Resultados del scraping',
        'attachments': 'Archivos descargados',
    }
    
    base_dir = Path(__file__).parent
    
    for dirname, description in required_dirs.items():
        dirpath = base_dir / dirname
        if dirpath.exists():
            count = len(list(dirpath.iterdir()))
            print(f"   ✓ {dirname:25} ({description}) - {count} elementos")
        else:
            print(f"   ⚠ {dirname:25} ({description}) - No existe (se creará automáticamente)")
    
    return True

def check_credentials():
    """Verifica si existen credenciales guardadas"""
    print_section("5. Verificando credenciales")
    
    base_dir = Path(__file__).parent
    creds_file = base_dir / 'webdesk_credentials.json'
    
    if creds_file.exists():
        import json
        try:
            with open(creds_file) as f:
                data = json.load(f)
            
            has_cookies = 'cookies' in data
            has_token = 'csrf_token' in data
            
            print(f"   ✓ Archivo encontrado: webdesk_credentials.json")
            print(f"     → Cookies: {'✓' if has_cookies else '✗'}")
            print(f"     → CSRF Token: {'✓' if has_token else '✗'}")
            
            if 'timestamp' in data:
                print(f"     → Guardada el: {data['timestamp']}")
            
            if has_cookies and has_token:
                print("   ✓ Credenciales completas y listas para usar")
                return True
            else:
                print("   ⚠ Credenciales incompletas")
                return False
        except Exception as e:
            print(f"   ✗ Error leyendo credenciales: {str(e)}")
            return False
    else:
        print(f"   ⚠ Credenciales no encontradas")
        print(f"     → Necesitas ejecutar: python auth_helper.py")
        return False

def test_imports():
    """Intenta importar los módulos del proyecto"""
    print_section("6. Probando imports")
    
    try:
        from http_scraper import WebdeskHTTPScraper
        print("   ✓ http_scraper.WebdeskHTTPScraper")
    except Exception as e:
        print(f"   ✗ http_scraper: {str(e)}")
        return False
    
    try:
        from auth_helper import AuthenticationHelper
        print("   ✓ auth_helper.AuthenticationHelper")
    except Exception as e:
        print(f"   ✗ auth_helper: {str(e)}")
        return False
    
    return True

def main():
    """Ejecuta todas las verificaciones"""
    print("\n")
    print("█" * 70)
    print("█" + " " * 68 + "█")
    print("█" + "  WEBDESK SCRAPER - VERIFICADOR DE ENTORNO".center(66) + "  █")
    print("█" + " " * 68 + "█")
    print("█" * 70)
    
    checks = [
        ("Python", check_python_version),
        ("Dependencias", check_dependencies),
        ("Archivos", check_files),
        ("Directorios", check_directories),
        ("Credenciales", check_credentials),
        ("Imports", test_imports),
    ]
    
    results = []
    
    for name, check_func in checks:
        try:
            result = check_func()
            results.append((name, result))
        except Exception as e:
            print(f"\n✗ Error en verificación de {name}: {str(e)}")
            results.append((name, False))
    
    # Resumen
    print_section("RESUMEN DE VERIFICACIÓN")
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✓ OK" if result else "✗ ERROR"
        print(f"   {status:6} - {name}")
    
    print(f"\n   Total: {passed}/{total} verificaciones pasadas")
    
    if passed == total:
        print("\n✅ ¡Entorno configurado correctamente!")
        print("\n   Próximos pasos:")
        print("   1. Si necesitas credenciales: python auth_helper.py")
        print("   2. Para ejecutar scraper: python run_http_scraper.py")
        print("   3. Ver guía: GUIA_HTTP_SCRAPER.md")
        return 0
    elif passed >= total - 2:
        print("\n⚠️  Hay algunos problemas menores:")
        print("   • Algunos archivos no encontrados (se crearán automáticamente)")
        print("   • Credenciales no configuradas (ejecuta: python auth_helper.py)")
        print("\n   El scraper probablemente funcione, pero verifica primero.")
        return 1
    else:
        print("\n❌ Hay problemas que necesitan ser solucionados.")
        print("   Ver detalles arriba ↑")
        return 2

if __name__ == "__main__":
    sys.exit(main())
