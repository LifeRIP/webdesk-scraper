"""PDF export and attachment-image embedding for Webdesk scraper."""

from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import unquote
from xml.sax.saxutils import escape


class WebdeskPDFExportMixin:
    """PDF generation and image attachment helpers."""

    def _looks_like_image_attachment(self, attachment: Dict[str, Any], content_type: str = "") -> bool:
        """Determina si un adjunto parece ser una imagen."""
        if content_type.lower().startswith("image/"):
            return True

        image_extensions = (
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".bmp",
            ".webp",
            ".tif",
            ".tiff",
        )

        file_name = unquote(str(attachment.get("nombre", ""))).lower()
        file_url = unquote(str(attachment.get("url", "")).split("?", 1)[0]).lower()

        return file_name.endswith(image_extensions) or file_url.endswith(image_extensions)

    def _looks_like_image_bytes(self, content_bytes: bytes) -> bool:
        """Detecta imágenes por firma binaria (magic bytes)."""
        if not content_bytes:
            return False

        if content_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            return True
        if content_bytes.startswith(b"\xff\xd8\xff"):
            return True
        if content_bytes.startswith(b"GIF87a") or content_bytes.startswith(b"GIF89a"):
            return True
        if content_bytes.startswith(b"BM"):
            return True
        if len(content_bytes) >= 12 and content_bytes[:4] == b"RIFF" and content_bytes[8:12] == b"WEBP":
            return True
        if content_bytes.startswith(b"II*\x00") or content_bytes.startswith(b"MM\x00*"):
            return True

        return False

    def _content_disposition_looks_like_image(self, content_disposition: str) -> bool:
        """Detecta extensión de imagen en Content-Disposition."""
        if not content_disposition:
            return False

        header = unquote(content_disposition).lower()
        return any(
            ext in header
            for ext in (
                ".png",
                ".jpg",
                ".jpeg",
                ".gif",
                ".bmp",
                ".webp",
                ".tif",
                ".tiff",
            )
        )

    def _collect_all_attachments(self, task: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Reúne adjuntos de tarea y comentarios en una sola lista sin duplicar URLs."""
        attachments: List[Dict[str, Any]] = []
        seen_urls = set()

        for attachment in task.get("archivos_adjuntos", []):
            url = str(attachment.get("url", "")).strip()
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            attachments.append(
                {
                    "nombre": attachment.get("nombre", "archivo"),
                    "url": url,
                    "source": "tarea",
                }
            )

        for idx, comment in enumerate(task.get("comentarios", []), start=1):
            for attachment in comment.get("archivos_adjuntos", []):
                url = str(attachment.get("url", "")).strip()
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                attachments.append(
                    {
                        "nombre": attachment.get("nombre", "archivo"),
                        "url": url,
                        "source": f"comentario {idx}",
                    }
                )

        return attachments

    def _download_attachment_bytes(
        self,
        attachment: Dict[str, Any],
        cache: Dict[str, Optional[bytes]],
    ) -> Optional[bytes]:
        """Descarga bytes de un adjunto reutilizando caché por URL."""
        url = str(attachment.get("url", "")).strip()
        if not url:
            return None

        if url in cache:
            return cache[url]

        try:
            response = self._request("GET", url, timeout=40)
            content_type = response.headers.get("Content-Type", "")
            content_disposition = response.headers.get("Content-Disposition", "")

            looks_like_image = self._looks_like_image_attachment(
                attachment,
                content_type=content_type,
            )

            if not looks_like_image:
                looks_like_image = self._content_disposition_looks_like_image(content_disposition)

            if not looks_like_image:
                looks_like_image = self._looks_like_image_bytes(response.content)

            if not looks_like_image:
                cache[url] = None
                return None

            cache[url] = response.content
            return cache[url]
        except Exception as e:
            print(
                f"  ⚠️  No se pudo descargar adjunto '{attachment.get('nombre', 'archivo')}': {str(e)}"
            )
            cache[url] = None
            return None

    def save_pdf_report(
        self,
        filename: Optional[str] = None,
        include_attachment_images: bool = True,
    ) -> Optional[Path]:
        """Genera un PDF con tareas e inserta adjuntos que sean imágenes."""
        if not self.tasks:
            print("✗ No hay tareas para exportar a PDF")
            return None

        try:
            from reportlab.lib import colors  # type: ignore
            from reportlab.lib.pagesizes import A4  # type: ignore
            from reportlab.lib.styles import getSampleStyleSheet  # type: ignore
            from reportlab.lib.units import cm  # type: ignore
            from reportlab.lib.utils import ImageReader  # type: ignore
            from reportlab.platypus import (  # type: ignore
                Image,
                PageBreak,
                Paragraph,
                SimpleDocTemplate,
                Spacer,
                Table,
                TableStyle,
            )
        except ImportError:
            print("✗ Falta dependencia para PDF. Instala reportlab: pip install reportlab")
            return None

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_name = filename or f"tasks_{timestamp}.pdf"
        output_file = self.output_dir / output_name

        doc = SimpleDocTemplate(
            str(output_file),
            pagesize=A4,
            leftMargin=1.6 * cm,
            rightMargin=1.6 * cm,
            topMargin=1.4 * cm,
            bottomMargin=1.4 * cm,
        )

        styles = getSampleStyleSheet()
        story = []

        story.append(Paragraph("Reporte de Tareas - Webdesk", styles["Title"]))
        story.append(Paragraph(f"Generado: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles["Normal"]))
        story.append(Paragraph(f"Total de tareas: {len(self.tasks)}", styles["Normal"]))
        story.append(Spacer(1, 0.45 * cm))

        image_cache: Dict[str, Optional[bytes]] = {}

        for index, task in enumerate(self.tasks, start=1):
            if index > 1:
                story.append(PageBreak())

            task_id = escape(str(task.get("id", "")))
            task_title = escape(str(task.get("titulo", "Sin título")))
            story.append(Paragraph(f"Tarea #{task_id}: {task_title}", styles["Heading2"]))
            story.append(Spacer(1, 0.2 * cm))

            base_info = [
                ["Estado", escape(str(task.get("estado", "")))],
                ["Prioridad", escape(str(task.get("prioridad", "")))],
                ["Proyecto", escape(str(task.get("proyecto", "")))],
                ["Creador", escape(str(task.get("creador", "")))],
                ["Fecha inicio", escape(str(task.get("fecha_inicio", "")))],
                ["Fecha vencimiento", escape(str(task.get("fecha_vencimiento", "")))],
                ["Asignados", escape(", ".join(task.get("asignados", [])))],
                ["Seguidores", escape(", ".join(task.get("seguidores", [])))],
                ["Tags", escape(", ".join(task.get("tags", [])))],
            ]

            info_table = Table(base_info, colWidths=[3.3 * cm, doc.width - 3.3 * cm])
            info_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                        ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 9),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(info_table)
            story.append(Spacer(1, 0.3 * cm))

            description = escape(str(task.get("descripcion", "") or "Sin descripción")).replace("\n", "<br/>")
            story.append(Paragraph("Descripción", styles["Heading3"]))
            story.append(Paragraph(description, styles["BodyText"]))
            story.append(Spacer(1, 0.25 * cm))

            checklist_items = task.get("lista_verificacion", [])
            story.append(Paragraph("Checklist", styles["Heading3"]))
            if checklist_items:
                for item in checklist_items:
                    prefix = "[x]" if item.get("completado") else "[ ]"
                    text = escape(str(item.get("texto", "")))
                    story.append(Paragraph(f"{prefix} {text}", styles["Normal"]))
            else:
                story.append(Paragraph("Sin ítems", styles["Normal"]))
            story.append(Spacer(1, 0.25 * cm))

            comments = task.get("comentarios", [])
            story.append(Paragraph(f"Comentarios ({len(comments)})", styles["Heading3"]))
            if comments:
                for comment in comments[:8]:
                    author = escape(str(comment.get("autor", "Desconocido")))
                    date = escape(str(comment.get("fecha", "")))
                    content = escape(str(comment.get("contenido", ""))).replace("\n", "<br/>")
                    story.append(Paragraph(f"{author} - {date}", styles["Italic"]))
                    story.append(Paragraph(content or "(sin contenido)", styles["Normal"]))
                    story.append(Spacer(1, 0.1 * cm))
            else:
                story.append(Paragraph("Sin comentarios", styles["Normal"]))
            story.append(Spacer(1, 0.25 * cm))

            all_attachments = self._collect_all_attachments(task)
            story.append(Paragraph(f"Adjuntos ({len(all_attachments)})", styles["Heading3"]))
            if all_attachments:
                for attachment in all_attachments:
                    name = escape(str(attachment.get("nombre", "archivo")))
                    source = escape(str(attachment.get("source", "adjunto")))
                    story.append(Paragraph(f"- {name} ({source})", styles["Normal"]))
            else:
                story.append(Paragraph("Sin adjuntos", styles["Normal"]))

            if include_attachment_images and all_attachments:
                story.append(Spacer(1, 0.2 * cm))
                story.append(Paragraph("Imágenes adjuntas", styles["Heading3"]))

                images_added = 0
                for attachment in all_attachments:
                    image_bytes = self._download_attachment_bytes(attachment, image_cache)
                    if not image_bytes:
                        continue

                    try:
                        image_reader = ImageReader(BytesIO(image_bytes))
                        width, height = image_reader.getSize()
                    except Exception:
                        continue

                    if width <= 0 or height <= 0:
                        continue

                    max_width = doc.width
                    max_height = 9.5 * cm
                    scale = min(max_width / width, max_height / height, 1.0)

                    story.append(Spacer(1, 0.1 * cm))
                    caption_name = escape(str(attachment.get("nombre", "imagen")))
                    caption_source = escape(str(attachment.get("source", "adjunto")))
                    story.append(Paragraph(f"{caption_name} ({caption_source})", styles["Italic"]))
                    story.append(Image(BytesIO(image_bytes), width=width * scale, height=height * scale))
                    images_added += 1

                if images_added == 0:
                    story.append(
                        Paragraph("No se encontraron imágenes adjuntas descargables.", styles["Normal"])
                    )

        try:
            doc.build(story)
            print(f"\n💾 PDF generado en: {output_file}")
            return output_file
        except Exception as e:
            print(f"✗ Error generando PDF: {str(e)}")
            return None
