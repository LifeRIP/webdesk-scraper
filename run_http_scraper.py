"""
Script principal para ejecutar el HTTP scraper de Webdesk

Workflow:
1. Verifica si existen credenciales guardadas
2. Si no existen, abre el navegador para que inicies sesión
3. Obtiene y guarda cookies + token CSRF
4. Ejecuta el scraper para obtener todas las tareas
5. Guarda resultados en JSON y genera reporte
"""

import json
import sys
from pathlib import Path


if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from auth_helper import AuthenticationHelper
from http_scraper import WebdeskHTTPScraper


def main():
    """Función principal del scraper"""
    
    print("=" * 70)
    print("🕷️  WEBDESK HTTP SCRAPER")
    print("=" * 70)
    
    # Paso 1: Obtener credenciales
    print("\n📋 PASO 1: Verificando credenciales...")
    print("-" * 70)
    
    auth_helper = AuthenticationHelper()
    credentials_file = Path("webdesk_credentials.json")
    
    # Intentar cargar credenciales guardadas
    cookies, csrf_token = auth_helper.load_credentials()
    
    if not cookies or not csrf_token:
        print("\n⚠️  No se encontraron credenciales previas")
        print("Necesitaremos hacer login en Webdesk...")
        
        opcion = input("¿Continuar? (s/n): ").strip().lower()
        if opcion != 's':
            print("❌ Cancelado por el usuario")
            return
        
        # Obtener nuevas credenciales
        cookies, csrf_token = auth_helper.get_credentials()
        
        if not cookies or not csrf_token:
            print("❌ No fue posible obtener las credenciales")
            return
        
        # Guardar para futuro uso
        auth_helper.save_credentials(cookies, csrf_token)
    
    print("✅ Credenciales listas")
    
    # Paso 2: Configurar scraper
    print("\n📋 PASO 2: Configurando scraper...")
    print("-" * 70)
    
    scraper = WebdeskHTTPScraper()
    scraper.setup_session(cookies, csrf_token)
    
    # Paso 3: Ejecutar scraper
    print("\n📋 PASO 3: Ejecutando scraper...")
    print("-" * 70)
    
    # Preguntar si desea limitar el número de tareas
    limit_str = input("\n¿Limitar número de tareas? (dejar en blanco para todas): ").strip()
    limit = None
    
    if limit_str.isdigit():
        limit = int(limit_str)
        print(f"  → Limitado a {limit} tareas")
    else:
        print("  → Scrapeando todas las tareas")
    
    # Ejecutar scraping
    try:
        scraper.scrape_all(limit=limit)
    except KeyboardInterrupt:
        print("\n\n⚠️  Scraping interrumpido por el usuario")
        print(f"   Se procesaron {len(scraper.tasks)} tareas antes de interrumpir")
    except Exception as e:
        print(f"\n❌ Error durante scraping: {str(e)}")
        return
    
    if not scraper.tasks:
        print("❌ No se pudieron scrapear ninguna tarea")
        return
    
    # Paso 4: Guardar resultados
    print("\n📋 PASO 4: Guardando resultados...")
    print("-" * 70)
    
    # Guardar en JSON (por defecto)
    print("\nFormatos disponibles:")
    print("  1. JSON (recomendado)")
    print("  2. CSV")
    print("  3. PDF (incluye imágenes adjuntas)")
    print("  4. JSON + CSV + PDF")
    
    formato = input("Selecciona formato (1-4, defecto=1): ").strip() or "1"
    
    try:
        if formato == "1":
            scraper.save_results(format='json')
        elif formato == "2":
            scraper.save_results(format='csv')
        elif formato == "3":
            scraper.save_results(format='pdf')
        elif formato == "4":
            scraper.save_results(format='json')
            scraper.save_results(format='csv')
            scraper.save_results(format='pdf')
        else:
            print("⚠️  Opción no válida, guardando en JSON...")
            scraper.save_results(format='json')
    except Exception as e:
        print(f"❌ Error guardando resultados: {str(e)}")
        return
    
    # Paso 5: Generar reporte
    print("\n📋 PASO 5: Generando reporte...")
    print("-" * 70)
    
    scraper.generate_report()
    
    # Resumen final
    print("\n" + "=" * 70)
    print("✅ SCRAPING COMPLETADO EXITOSAMENTE")
    print("=" * 70)
    print(f"\n📊 Resumen:")
    print(f"  • Total de tareas: {len(scraper.tasks)}")
    print(f"  • Archivos en: {scraper.output_dir}/")
    print(f"  • Credenciales guardadas en: {credentials_file}")
    print(f"\n💡 Próximos pasos:")
    print(f"  • Los resultados están en la carpeta '{scraper.output_dir}/'")
    print(f"  • Para ejecutar nuevamente: python run_http_scraper.py")
    print(f"  • Las credenciales se reutilizarán automáticamente")
    
    # Limpiar credenciales si lo desea
    print(f"\n🔒 Seguridad:")
    limpiar = input("¿Deseas eliminar las credenciales guardadas por seguridad? (s/n): ").strip().lower()
    if limpiar == 's':
        if credentials_file.exists():
            credentials_file.unlink()
            print("✓ Credenciales eliminadas")
    else:
        print("✓ Credenciales mantienen en: " + str(credentials_file))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Operación cancelada por el usuario")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error no esperado: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
