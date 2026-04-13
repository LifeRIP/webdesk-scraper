"""Output writers and report generation for Webdesk scraper."""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional


class WebdeskOutputMixin:
    """JSON/CSV/PDF output and summary reporting."""

    def save_results(self, format: str = "json") -> Optional[Path]:
        """Guarda los resultados en archivo."""
        if not self.tasks:
            print("✗ No hay tareas para guardar")
            return None

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        if format.lower() == "json":
            output_file = self.output_dir / f"tasks_{timestamp}.json"
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(self.tasks, f, ensure_ascii=False, indent=2)
            print(f"\n💾 Resultados guardados en: {output_file}")

        elif format.lower() == "csv":
            import csv

            output_file = self.output_dir / f"tasks_{timestamp}.csv"

            all_keys = set()
            for task in self.tasks:
                all_keys.update(task.keys())

            with open(output_file, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=sorted(all_keys))
                writer.writeheader()

                for task in self.tasks:
                    task_copy = task.copy()
                    for key, value in task_copy.items():
                        if isinstance(value, list):
                            task_copy[key] = json.dumps(value, ensure_ascii=False)
                    writer.writerow(task_copy)

            print(f"\n💾 Resultados guardados en: {output_file}")

        elif format.lower() == "pdf":
            output_file = self.save_pdf_report()
            if output_file is None:
                return None

        else:
            print(f"✗ Formato no soportado: {format}")
            return None

        return output_file

    def generate_report(self) -> None:
        """Genera un reporte de las tareas scrapeadas."""
        if not self.tasks:
            print("\n⚠️  No hay tareas para generar reporte")
            return

        print("\n" + "=" * 70)
        print("📊 REPORTE DE SCRAPING")
        print("=" * 70)

        print(f"\n📌 Total de tareas scrapeadas: {len(self.tasks)}")

        estados = {}
        for task in self.tasks:
            estado = task.get("estado", "Sin estado")
            estados[estado] = estados.get(estado, 0) + 1

        if estados:
            print("\n📈 Tareas por estado:")
            for estado, count in sorted(estados.items(), key=lambda x: x[1], reverse=True):
                porcentaje = (count / len(self.tasks)) * 100
                print(f"   - {estado}: {count} ({porcentaje:.1f}%)")

        prioridades = {}
        for task in self.tasks:
            prioridad = task.get("prioridad", "Sin prioridad")
            prioridades[prioridad] = prioridades.get(prioridad, 0) + 1

        if prioridades:
            print("\n🎯 Tareas por prioridad:")
            for prioridad, count in sorted(prioridades.items(), key=lambda x: x[1], reverse=True):
                porcentaje = (count / len(self.tasks)) * 100
                print(f"   - {prioridad}: {count} ({porcentaje:.1f}%)")

        proyectos = {}
        for task in self.tasks:
            proyecto = task.get("proyecto", "Sin proyecto")
            if proyecto:
                proyectos[proyecto] = proyectos.get(proyecto, 0) + 1

        if proyectos:
            print("\n📁 Tareas por proyecto:")
            for proyecto, count in sorted(proyectos.items(), key=lambda x: x[1], reverse=True)[:10]:
                print(f"   - {proyecto}: {count}")

        total_adjuntos = sum(len(task.get("archivos_adjuntos", [])) for task in self.tasks)
        print(f"\n📎 Total de archivos adjuntos: {total_adjuntos}")

        total_comentarios = sum(len(task.get("comentarios", [])) for task in self.tasks)
        print(f"\n💬 Total de comentarios: {total_comentarios}")

        asignados_set = set()
        for task in self.tasks:
            for asignado in task.get("asignados", []):
                asignados_set.add(asignado)
        print(f"\n👥 Personas asignadas: {len(asignados_set)}")

        print("\n" + "=" * 70)
